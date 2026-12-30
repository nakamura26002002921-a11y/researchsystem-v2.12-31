# lib/importer.py
# ============================================================
# Usage:
# ============================================================

"""Markdown(YAML フロントマター付き)の取り込み。

フロントマター: key, type, title, project, visibility, sensitivity, links[{type,to}]
- key で再取り込みを冪等にする(attrs の import_key に保存)。
- 取り込み以外(画面など)で編集されたノードは上書きしない。警告を出す。
- links から消えたエッジは削除しない(削除機能は無い)。警告を出す。
- 1件でもエラーなら、呼び出し側が全体をロールバックする。
"""
from dataclasses import dataclass
from pathlib import Path

import yaml

from lib import graph, nodes
from lib.access import Actor, LGError, make_actor
from lib.db import audit

KEYS = {"key", "type", "title", "project", "visibility", "sensitivity", "links"}


@dataclass
class Doc:
    filename: str
    owner: str
    meta: dict
    body: str


# ---------- 入口 ----------
def import_dir(conn, actor: Actor, directory: str) -> dict:
    """ディレクトリ内の *.md を actor の記録として取り込む。1件でも失敗すれば全体を取り消す。"""
    paths = sorted(Path(directory).glob("*.md"))
    if not paths:
        raise LGError(f"Markdown ファイルが見つかりません: {directory}")
    docs, errors = [], []
    for path in paths:
        try:
            docs.append(read_doc(path, actor.name, path.name))
        except ValueError as exc:
            errors.append(f"{path.name}: {exc}")
    if errors:
        raise LGError("\n".join(errors))
    report = run_import(conn, docs)
    if report["errors"]:
        raise LGError("\n".join(report["errors"]))  # 例外 → 全体ロールバック
    audit(conn, actor, "import_md")
    return report


def read_doc(path: Path, owner: str, name: str) -> Doc:
    meta, body = parse_markdown(path.read_text(encoding="utf-8"))
    return Doc(name, owner, meta, body)


def run_import(conn, docs: list[Doc]) -> dict:
    """検証 → ノード → エッジの順。errors が空でなければ呼び出し側で rollback すること。"""
    rep = {"created": 0, "updated": 0, "unchanged": 0, "skipped": 0, "links": 0, "warnings": [], "errors": []}
    actors = _validate(conn, docs, rep)
    if rep["errors"]:
        return rep
    done = _upsert_all(conn, docs, actors, rep)
    for doc in docs:  # 2段階目: リンク(他の key や他ユーザーの key も参照できる)
        pair = (doc.owner, doc.meta["key"])
        if pair not in done:
            continue
        node, state = done[pair]
        linked = _link(conn, actors[doc.owner], doc, node["id"], done, rep)
        if state != "created":
            _warn_removed_edges(conn, doc, node["id"], linked, rep)
    return rep


# ---------- 検証 ----------
def _validate(conn, docs: list[Doc], rep: dict) -> dict:
    """書き込む前に全件を検証する。戻り値: {owner: Actor}"""
    actors, seen = {}, set()
    for doc in docs:
        try:
            actors.setdefault(doc.owner, make_actor(conn, doc.owner, "import"))
            _check_meta(doc.meta)
            if (doc.owner, doc.meta["key"]) in seen:
                raise ValueError(f"key が重複しています: {doc.meta['key']}")
            seen.add((doc.owner, doc.meta["key"]))
        except (ValueError, LGError) as exc:
            rep["errors"].append(f"{doc.filename}: {exc}")
    return actors


def _check_meta(meta: dict) -> None:
    if set(meta) - KEYS:
        raise ValueError(f"未知のキー: {', '.join(sorted(map(str, set(meta) - KEYS)))}")
    for k in ("key", "type", "title"):
        if not isinstance(meta.get(k), str) or not meta[k].strip():
            raise ValueError(f"{k} は空でない文字列で指定してください")
    if "project" in meta and not (isinstance(meta["project"], str) and meta["project"].strip()):
        raise ValueError("project は空でない文字列で指定してください")
    links = meta.get("links", [])
    if not isinstance(links, list) or any(
        not isinstance(l, dict) or set(l) != {"type", "to"}
        or not all(isinstance(l[x], str) and l[x].strip() for x in ("type", "to")) for l in links):
        raise ValueError("links は [{type, to}] のリストで指定してください")


# ---------- ノード ----------
def _upsert_all(conn, docs: list[Doc], actors: dict, rep: dict) -> dict:
    """1段階目: 全ノードの作成・更新。戻り値: {(owner, key): (ノード, 状態)}"""
    done = {}
    for doc in docs:
        try:
            node, state = _upsert(conn, actors[doc.owner], doc)
        except LGError as exc:
            rep["errors"].append(f"{doc.filename}: {exc}")
            continue
        done[(doc.owner, doc.meta["key"])] = (node, state)
        rep[state] += 1
        if state == "skipped":
            rep["warnings"].append(f"{doc.filename}: 取り込み以外で編集されているため上書きしません ({node['id']})")
    return done


def _upsert(conn, actor: Actor, doc: Doc):
    m = doc.meta
    project_id = None
    if "project" in m:
        row = conn.execute("SELECT id FROM projects WHERE name = ?", (m["project"],)).fetchone()
        if row is None:
            raise LGError(f"プロジェクトが見つかりません: {m['project']}")
        project_id = row["id"]
    vis, sens = m.get("visibility", "private"), m.get("sensitivity", "internal")
    old = nodes.find_by_import_key(conn, actor, actor.user_id, m["key"])
    if old is None:
        node = nodes.create_node(conn, actor, type=m["type"], title=m["title"], body=doc.body,
                               project_id=project_id, visibility=vis, sensitivity=sens,
                               attrs={"import_key": m["key"]})
        return node, "created"
    if old["type"] != m["type"] or old["project_id"] != project_id:
        raise LGError("type と project は再取り込みでは変更できません")
    if not nodes.last_edit_by_import(conn, old["id"]):
        return old, "skipped"
    if (old["title"], old["body"], old["visibility"], old["sensitivity"]) == (m["title"], doc.body, vis, sens):
        return old, "unchanged"
    node = nodes.update_node(conn, actor, old["id"], version=old["version"], title=m["title"], body=doc.body,
                           visibility=vis, sensitivity=sens, reason="Markdown 再取り込み")
    return node, "updated"


# ---------- エッジ ----------
def _link(conn, actor: Actor, doc: Doc, src_id: str, done: dict, rep: dict) -> set:
    """1ファイル分のエッジを張る。戻り値: 張った (型, 相手ID) の集合。"""
    linked = set()
    for link in doc.meta.get("links", []):
        target = _find_target(conn, actor, doc, link["to"], done)
        if target is None:
            rep["errors"].append(f"{doc.filename}: 参照先が見つかりません: {link['to']}")
            continue
        try:
            graph.add_edge(conn, actor, src_id, link["type"], target["id"], note="import")
        except LGError as exc:
            rep["errors"].append(f"{doc.filename}: {exc}")
            continue
        linked.add((link["type"], target["id"]))
        rep["links"] += 1
    return linked


def _find_target(conn, actor: Actor, doc: Doc, to: str, done: dict):
    """links の to("key" か "owner:key")が指すノード。無ければ None。"""
    owner, _, key = to.rpartition(":")
    if (owner or doc.owner, key) in done:
        return done[(owner or doc.owner, key)][0]
    if not owner:
        return nodes.find_by_import_key(conn, actor, actor.user_id, key)
    user = conn.execute("SELECT id FROM users WHERE name = ?", (owner,)).fetchone()
    return nodes.find_by_import_key(conn, actor, user["id"], key) if user else None


def _warn_removed_edges(conn, doc: Doc, src_id: str, linked: set, rep: dict) -> None:
    for e in conn.execute("SELECT type, dst_id FROM edges WHERE src_id=? AND note='import'", (src_id,)):
        if (e["type"], e["dst_id"]) not in linked:
            rep["warnings"].append(f"{doc.filename}: links から消えたエッジ(削除しません): {e['type']} → {e['dst_id']}")


# ---------- 読み込み ----------
def parse_markdown(text: str) -> tuple[dict, str]:
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        raise ValueError("YAML フロントマターがありません")
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        raise ValueError("フロントマターが閉じていません")
    try:
        meta = yaml.safe_load("".join(lines[1:end]))
    except yaml.YAMLError as exc:
        raise ValueError(f"YAML を解析できません: {exc}") from exc
    if not isinstance(meta, dict):
        raise ValueError("フロントマターはマッピングで指定してください")
    return meta, "".join(lines[end + 1:]).strip()

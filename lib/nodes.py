# lib/nodes.py
# ============================================================
# Usage:
# ============================================================

"""記録(ノード)の作成・取得・編集・検索。
第1引数は conn、第2引数は Actor。commit はしない(features/commands.py の execute が行う)。
"""
import json
import sqlite3

from lib.access import (
    Actor,
    LGError,
    can_view,
    find_visible,
    member_projects,
    validate_task,
    visible_row,
)
from lib.config import SENSITIVITIES, VISIBILITIES, load_schema
from lib.db import audit, new_id, node_origin, now

MAX_SEARCH = 20


# ---------- 作成・取得・編集 ----------
def create_node(conn, actor: Actor, *, type: str, title: str, body: str = "", project_id=None,
                visibility: str = "private", sensitivity: str = "internal",
                attrs: dict | None = None, reason: str = "created") -> dict:
    if type not in load_schema()["node_types"]:
        raise LGError(f"未定義のノード型: {type}")
    if not isinstance(title, str) or not title.strip():
        raise LGError("title は空でない文字列で指定してください")
    check_fields(visibility, sensitivity, project_id)
    validate_task(conn, actor, type, attrs or {}, visibility, project_id)
    if project_id is not None and project_id not in member_projects(conn, actor.user_id):
        raise LGError("所属していないプロジェクトには作成できません", 403)
    node_id, ts = new_id(conn, "N", "nodes"), now()
    try:
        conn.execute(
            "INSERT INTO nodes (id,type,title,body,project_id,owner_id,visibility,sensitivity,"
            "attrs_json,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (node_id, type, title, body, project_id, actor.user_id, visibility, sensitivity,
             json.dumps(attrs or {}, ensure_ascii=False), ts, ts),
        )
    except sqlite3.IntegrityError as exc:
        raise LGError("制約違反です(import_key の重複など)") from exc
    node = node_dict(conn.execute("SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone(), conn)
    _save_revision(conn, actor, node, reason)
    node["origin"] = node_origin(conn, node_id)
    audit(conn, actor, "create_node", [node_id])
    return node


def get_node(conn, actor: Actor, node_id: str) -> dict:
    row = visible_row(conn, actor, node_id)
    audit(conn, actor, "get_node", [node_id])
    return node_dict(row, conn)


def update_node(conn, actor: Actor, node_id: str, *, version: int, title=None, body=None,
                attrs=None, visibility=None, sensitivity=None, reason: str = "") -> dict:
    """owner のみ。version 一致が必要。type / project / owner は変えられない。import_key も変えられない。"""
    row = visible_row(conn, actor, node_id)
    if row["owner_id"] != actor.user_id:
        raise LGError("編集できるのは owner のみです", 403)
    if row["version"] != version:
        raise LGError("バージョンが競合しています。再読み込みしてやり直してください", 409)
    new = {
        "title": row["title"] if title is None else title,
        "body": row["body"] if body is None else body,
        "visibility": row["visibility"] if visibility is None else visibility,
        "sensitivity": row["sensitivity"] if sensitivity is None else sensitivity,
    }
    if not isinstance(new["title"], str) or not new["title"].strip():
        raise LGError("title は空でない文字列で指定してください")
    check_fields(new["visibility"], new["sensitivity"], row["project_id"])
    old_attrs = json.loads(row["attrs_json"])
    new_attrs = old_attrs if attrs is None else dict(attrs)
    if "import_key" not in new_attrs and "import_key" in old_attrs:
        new_attrs["import_key"] = old_attrs["import_key"]  # 指定が無ければ元の値を保持する
    if new_attrs.get("import_key") != old_attrs.get("import_key"):
        raise LGError("import_key は変更できません")
    validate_task(conn, actor, row["type"], new_attrs, new["visibility"], row["project_id"])
    cur = conn.execute(
        "UPDATE nodes SET title=?, body=?, visibility=?, sensitivity=?, attrs_json=?, "
        "version=version+1, updated_at=? WHERE id=? AND version=?",
        (new["title"], new["body"], new["visibility"], new["sensitivity"],
         json.dumps(new_attrs, ensure_ascii=False), now(), node_id, version),
    )
    if cur.rowcount != 1:  # 読み取り後に別の接続が同じ版を更新した
        raise LGError("バージョンが競合しています。再読み込みしてやり直してください", 409)
    node = node_dict(conn.execute("SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone(), conn)
    _save_revision(conn, actor, node, reason)
    audit(conn, actor, "update_node", [node_id])
    return node


# ---------- 一覧・絞り込み ----------
def visible_ids(conn, actor: Actor, ids: list[str]) -> list[str]:
    """渡されたIDのうち、いま見えるものだけ返す。"""
    visible = [i for i in dict.fromkeys(ids) if find_visible(conn, actor, i) is not None]
    audit(conn, actor, "visible", visible)
    return visible


def list_projects(conn, actor: Actor) -> list[dict]:
    rows = conn.execute(
        "SELECT p.id, p.name FROM projects p JOIN memberships m ON m.project_id = p.id "
        "WHERE m.user_id = ? ORDER BY p.id", (actor.user_id,))
    projects = [dict(r) for r in rows]
    audit(conn, actor, "projects")
    return projects


def find_by_import_key(conn, actor: Actor, owner_id: int, key: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM nodes WHERE owner_id=? AND json_extract(attrs_json,'$.import_key')=?",
        (owner_id, key),
    ).fetchone()
    return node_dict(row, conn) if row is not None and can_view(conn, actor, row) else None


def last_edit_by_import(conn, node_id: str) -> bool:
    """最新の改訂が取り込みによるものか。画面などで手編集されていれば False。"""
    row = conn.execute(
        "SELECT channel FROM node_revisions WHERE node_id=? ORDER BY version DESC LIMIT 1", (node_id,)
    ).fetchone()
    return row is not None and row["channel"] == "import"


# ---------- 検索 ----------
def search(conn, actor: Actor, q: str, *, type: str | None = None, project_id=None,
           limit: int = MAX_SEARCH) -> list[dict]:
    """空白区切りの OR 検索。一致した語数の多い順、同数なら bm25 順。見えるノードだけを返す。"""
    hits = _match_words(conn, list(dict.fromkeys(q.split())))
    projects = member_projects(conn, actor.user_id)
    found = []
    for node_id, h in hits.items():
        row = conn.execute("SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone()
        if not can_view(conn, actor, row, projects):
            continue
        if (type and row["type"] != type) or (project_id is not None and row["project_id"] != project_id):
            continue
        rank = h["rank"] if h["rank"] is not None else float("inf")
        found.append(((-len(h["words"]), rank, h["rowid"]), node_dict(row, conn)))
    found.sort(key=lambda item: item[0])
    result = [n for _, n in found[: min(limit, MAX_SEARCH)]]
    audit(conn, actor, "search", [n["id"] for n in result])
    return result


def _match_words(conn, words: list[str]) -> dict[str, dict]:
    """語ごとに一致するノードを集める。3文字以上は FTS5(trigram)、2文字以下は LIKE。
    戻り値: {id: {"words": 一致した語, "rank": 最良の bm25}}(権限はまだ見ていない)"""
    hits: dict[str, dict] = {}
    for word in words:
        if len(word) >= 3:
            phrase = '"' + word.replace('"', '""') + '"'  # FTS の構文文字を無害化
            rows = conn.execute(
                "SELECT n.id AS id, n.rowid AS rowid, bm25(nodes_fts) AS rank FROM nodes_fts "
                "JOIN nodes n ON n.rowid = nodes_fts.rowid WHERE nodes_fts MATCH ?", (phrase,))
        else:
            like = "%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            rows = conn.execute(
                "SELECT id, rowid, NULL AS rank FROM nodes WHERE title LIKE ? ESCAPE '\\' OR body LIKE ? ESCAPE '\\'",
                (like, like))
        for r in rows:
            h = hits.setdefault(r["id"], {"words": set(), "rank": None, "rowid": r["rowid"]})
            h["words"].add(word)
            if r["rank"] is not None:
                h["rank"] = r["rank"] if h["rank"] is None else min(h["rank"], r["rank"])
    return hits


# ---------- 共通の部品 ----------
def node_dict(row, conn: sqlite3.Connection | None = None) -> dict:
    d = dict(row)
    d["attrs"] = json.loads(d.pop("attrs_json"))
    if conn is not None:
        d["origin"] = node_origin(conn, d["id"])
    return d


def check_fields(visibility: str, sensitivity: str, project_id) -> None:
    if visibility not in VISIBILITIES:
        raise LGError(f"未知の visibility: {visibility}")
    if sensitivity not in SENSITIVITIES:
        raise LGError(f"未知の sensitivity: {sensitivity}")
    if visibility == "project" and project_id is None:
        raise LGError("visibility=project には project_id が必要です")


def _save_revision(conn, actor: Actor, node: dict, reason: str) -> None:
    snapshot = {key: value for key, value in node.items() if key != "origin"}
    conn.execute(
        "INSERT INTO node_revisions VALUES (?,?,?,?,?,?,?)",
        (node["id"], node["version"], json.dumps(snapshot, ensure_ascii=False),
         actor.user_id, now(), reason, actor.channel),
    )

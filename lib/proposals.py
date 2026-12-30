# lib/proposals.py
# ============================================================
# Usage:
# ============================================================

"""提案。AI は直接書き込まず提案を作り、依頼した本人が承認して初めてグラフに反映される。"""
import json

from lib.access import Actor, LGError, find_visible, not_found, strictest, validate_task, visible_row
from lib.config import SENSITIVITIES, edge_allowed, load_schema
from lib.db import audit, new_id, now
from lib.graph import add_edge
from lib.nodes import create_node

DECIDED = "この提案は決定済みです"


# ---------- 作成 ----------
def create_proposal(conn, actor: Actor, payload: dict, source_ids: list[str]) -> dict:
    """payload: type / title / body / attrs / links([{type,to}])。to は source_ids の中から選ぶ。"""
    schema = load_schema()
    _check_payload(payload, schema)
    sources = _sources(conn, actor, source_ids)
    types = {s["id"]: s["type"] for s in sources}
    links = _check_links(payload, schema, types)
    permissions = _inherit(sources)
    validate_task(conn, actor, payload["type"], payload.get("attrs", {}),
                  permissions["visibility"], permissions["project_id"])
    pid = new_id(conn, "P", "proposals")
    node = {"type": payload["type"], "title": payload["title"],
            "body": payload.get("body", ""), "attrs": payload.get("attrs", {})}
    stored = {"node": node, "links": links, "source_node_ids": list(types), "permissions": permissions}
    conn.execute("INSERT INTO proposals (id,requested_by,payload_json,created_at) VALUES (?,?,?,?)",
                 (pid, actor.user_id, json.dumps(stored, ensure_ascii=False), now()))
    audit(conn, actor, "create_proposal", list(types))
    return get_proposal(conn, actor, pid)


def _check_payload(payload: dict, schema: dict) -> None:
    allowed = {"type", "title", "body", "attrs", "links"}
    if not isinstance(payload, dict) or set(payload) - allowed:
        raise LGError("提案には type / title / body / attrs / links だけ指定できます")
    if payload.get("type") not in schema["node_types"]:
        raise LGError(f"未定義のノード型: {payload.get('type')}")
    title = payload.get("title")
    if not isinstance(title, str) or not title.strip():
        raise LGError("title は空でない文字列で指定してください")
    attrs = payload.get("attrs", {})
    if not isinstance(attrs, dict) or "import_key" in attrs:
        raise LGError("attrs はオブジェクトで、import_key は指定できません")


def _check_links(payload: dict, schema: dict, types: dict) -> list[dict]:
    """links を検証し、重複を除いて返す。types は {引用元ID: 型}。"""
    links, seen = [], set()
    for link in payload.get("links", []):
        if not isinstance(link, dict) or set(link) != {"type", "to"}:
            raise LGError("links の各要素は type / to だけで指定してください")
        if link["to"] not in types:
            raise LGError("links の to はツールが返したノードIDに限ります")
        if not edge_allowed(schema, link["type"], payload["type"], types[link["to"]]):
            raise LGError(f"未定義のエッジ型か組み合わせです: {link['type']}")
        if (link["type"], link["to"]) not in seen:
            seen.add((link["type"], link["to"]))
            links.append(link)
    return links


# ---------- 一覧・承認 ----------
def list_proposals(conn, actor: Actor, status: str | None = None) -> list[dict]:
    rows = conn.execute("SELECT id FROM proposals WHERE requested_by = ? ORDER BY created_at DESC, id",
                        (actor.user_id,)).fetchall()
    items = []
    for r in rows:
        p = get_proposal(conn, actor, r["id"])
        if status is not None and p["status"] != status:
            continue
        for link in p["payload"]["links"]:
            # 表示用にいま見える題名を付ける。payload には保存しない(承認時に書き戻されるため)
            row = find_visible(conn, actor, link["to"])
            link["to_title"] = row["title"] if row is not None else None
        items.append(p)
    audit(conn, actor, "proposals", [item["id"] for item in items])
    return items


def decide_proposal(conn, actor: Actor, proposal_id: str, approve: bool) -> dict:
    """承認・却下は依頼者本人のみ。途中で失敗すれば例外になり、execute が全体をロールバックする。"""
    proposal = get_proposal(conn, actor, proposal_id)
    if proposal["status"] != "pending":
        raise LGError(DECIDED)
    (_approve if approve else _reject)(conn, actor, proposal_id, proposal["payload"])
    return get_proposal(conn, actor, proposal_id)


def _approve(conn, actor: Actor, proposal_id: str, payload: dict) -> None:
    """権限を再計算し、ノードとエッジをまとめて作る。"""
    sources = _sources(conn, actor, payload["source_node_ids"])  # 見えなくなっていたらここで失敗
    perms = _inherit(sources)
    node = create_node(conn, actor, **payload["node"], **perms, reason=f"proposal {proposal_id}")
    edge_ids = [add_edge(conn, actor, node["id"], link["type"], link["to"])["id"] for link in payload["links"]]
    payload.update(permissions=perms, approved_node_id=node["id"], approved_edge_ids=edge_ids)
    cur = conn.execute(
        "UPDATE proposals SET status='approved', decided_at=?, payload_json=? WHERE id=? AND status='pending'",
        (now(), json.dumps(payload, ensure_ascii=False), proposal_id))
    if cur.rowcount != 1:  # 二重承認
        raise LGError(DECIDED)
    audit(conn, actor, "decide_proposal", [*payload["source_node_ids"], node["id"]])


def _reject(conn, actor: Actor, proposal_id: str, payload: dict) -> None:
    cur = conn.execute("UPDATE proposals SET status='rejected', decided_at=? WHERE id=? AND status='pending'",
                       (now(), proposal_id))
    if cur.rowcount != 1:  # 読み取り後に別の接続が決定した
        raise LGError(DECIDED)
    audit(conn, actor, "decide_proposal", payload["source_node_ids"])


# ---------- 共通の部品 ----------
def get_proposal(conn, actor: Actor, proposal_id: str) -> dict:
    row = conn.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
    if row is None or row["requested_by"] != actor.user_id:  # 依頼者以外には存在しないのと同じ
        raise not_found()
    d = dict(row)
    d["payload"] = json.loads(d.pop("payload_json"))
    return d


def _sources(conn, actor: Actor, ids: list[str]) -> list:
    """引用元の行。1つでも見えなければ失敗する。"""
    return [visible_row(conn, actor, node_id) for node_id in dict.fromkeys(ids)]


def _inherit(sources: list) -> dict:
    """提案ノードの権限。引用元の中で最も厳しい値をサーバーが計算する(LLM には指定させない)。"""
    if not sources:
        return {"visibility": "private", "sensitivity": "internal", "project_id": None}
    visibility = strictest((s["visibility"] for s in sources), ("lab", "project", "private"), "private")
    sensitivity = strictest((s["sensitivity"] for s in sources), SENSITIVITIES, "internal")
    projects = {s["project_id"] for s in sources if s["project_id"] is not None}
    if len(projects) > 1:  # 複数プロジェクトにまたがる → private
        return {"visibility": "private", "sensitivity": sensitivity, "project_id": None}
    project_id = next(iter(projects), None)
    if visibility == "project" and project_id is None:
        visibility = "private"
    return {"visibility": visibility, "sensitivity": sensitivity, "project_id": project_id}

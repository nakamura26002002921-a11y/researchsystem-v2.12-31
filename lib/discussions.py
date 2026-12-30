# lib/discussions.py
# ============================================================
# Usage:
# ============================================================

"""記録に付ける議論。対象の可視性を超えない範囲で作成する。"""
from lib.access import Actor, LGError, can_view, visible_row
from lib.config import SENSITIVITIES, VISIBILITIES
from lib.db import audit
from lib.graph import add_edge
from lib.nodes import create_node, node_dict


def discuss(conn, actor: Actor, target_id: str, title: str, body: str,
            visibility: str | None = None, sensitivity: str | None = None) -> dict:
    target = visible_row(conn, actor, target_id)
    permissions = _permissions(target, visibility, sensitivity)
    node = create_node(conn, actor, type="discussion", title=title, body=body, **permissions)
    edge = add_edge(conn, actor, node["id"], "discusses", target_id)
    audit(conn, actor, "discuss", [target_id, node["id"]])
    return {"node": node, "edge": edge}


def list_discussions(conn, actor: Actor, target_id: str) -> list[dict]:
    target = visible_row(conn, actor, target_id)
    rows = conn.execute(
        "SELECT n.* FROM nodes n JOIN edges e ON e.src_id=n.id "
        "WHERE e.type='discusses' AND e.dst_id=? ORDER BY e.created_at, e.rowid", (target["id"],)
    ).fetchall()
    items = [node_dict(row, conn) for row in rows if _visible(conn, actor, row)]
    audit(conn, actor, "discussions", [target_id, *(item["id"] for item in items)])
    return items


def _permissions(target, visibility: str | None, sensitivity: str | None) -> dict:
    visibility = target["visibility"] if visibility is None else visibility
    sensitivity = target["sensitivity"] if sensitivity is None else sensitivity
    if visibility not in VISIBILITIES or sensitivity not in SENSITIVITIES:
        raise LGError("議論の公開範囲または機密度が不正です")
    if VISIBILITIES.index(visibility) > VISIBILITIES.index(target["visibility"]):
        raise LGError("議論の公開範囲を対象より広くできません")
    if SENSITIVITIES.index(sensitivity) < SENSITIVITIES.index(target["sensitivity"]):
        raise LGError("議論の機密度を対象より低くできません")
    if visibility == "project" and target["project_id"] is None:
        raise LGError("対象にプロジェクトがないため公開範囲をprojectにできません")
    return {"visibility": visibility, "sensitivity": sensitivity, "project_id": target["project_id"]}


def _visible(conn, actor: Actor, row) -> bool:
    return can_view(conn, actor, row)

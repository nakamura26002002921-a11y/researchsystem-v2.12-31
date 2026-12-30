# lib/tasks.py
# ============================================================
# Usage:
# ============================================================

"""タスクの状態変更と担当者・owner向け一覧。"""
import json

from lib.access import LGError, can_view, validate_task, visible_row
from lib.db import audit, now
from lib.nodes import _save_revision, node_dict


def set_state(conn, actor, node_id: str, version: int, state: str) -> dict:
    row = visible_row(conn, actor, node_id)
    if row["type"] != "task":
        raise LGError("タスクではありません", 400)
    if actor.channel in ("agent", "mcp"):
        raise LGError("AI経路からタスクの状態は変更できません", 403)
    attrs = json.loads(row["attrs_json"])
    if row["owner_id"] != actor.user_id and attrs.get("assignee") != actor.name:
        raise LGError("担当者またはownerだけが状態を変更できます", 403)
    if row["version"] != version:
        raise LGError("バージョンが競合しています。再読み込みしてやり直してください", 409)
    attrs["state"] = state
    validate_task(conn, actor, row["type"], attrs, row["visibility"], row["project_id"])
    cur = conn.execute(
        "UPDATE nodes SET attrs_json=?, version=version+1, updated_at=? WHERE id=? AND version=?",
        (json.dumps(attrs, ensure_ascii=False), now(), node_id, version),
    )
    if cur.rowcount != 1:
        raise LGError("バージョンが競合しています。再読み込みしてやり直してください", 409)
    node = node_dict(conn.execute("SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone(), conn)
    _save_revision(conn, actor, node, "タスク状態変更")
    audit(conn, actor, "set_task_state", [node_id])
    return node


def list_tasks(conn, actor, state: str | None = None) -> list[dict]:
    if state is not None and state not in ("todo", "doing", "done"):
        raise LGError("stateはtodo / doing / doneのいずれかです")
    rows = conn.execute(
        "SELECT * FROM nodes WHERE type='task' AND (owner_id=? OR "
        "json_extract(attrs_json, '$.assignee')=?)", (actor.user_id, actor.name)).fetchall()
    tasks = []
    for row in rows:
        if state is not None and json.loads(row["attrs_json"]).get("state") != state:
            continue
        if can_view(conn, actor, row):
            tasks.append(node_dict(row, conn))
    tasks.sort(key=lambda node: (node["attrs"].get("due") is None,
                                node["attrs"].get("due") or "", node["updated_at"]))
    audit(conn, actor, "tasks", [node["id"] for node in tasks])
    return tasks

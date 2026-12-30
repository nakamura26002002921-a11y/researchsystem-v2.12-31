# lib/access.py
# ============================================================
# Usage:
# ============================================================

"""誰が何を見られるか。権限の判定はこのファイルだけに置く。"""
import sqlite3
from datetime import date
import re
from typing import NamedTuple

from lib.config import CHANNELS, SENSITIVITIES, channel_cap

NOT_FOUND = "指定された記録が見つかりません。"  # 不存在と権限なしで同じ文言にする
TASK_STATES = ("todo", "doing", "done")
TASK_ATTRS = {"assignee", "due", "state"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class LGError(Exception):
    """利用者向けの日本語メッセージを持つエラー。code は HTTP ステータス相当。"""

    def __init__(self, message: str, code: int = 400):
        super().__init__(message)
        self.code = code


class Actor(NamedTuple):
    user_id: int
    name: str
    channel: str
    cap: str  # この経路で返してよい sensitivity の上限


def validate_task(conn: sqlite3.Connection, actor: Actor, node_type: str, attrs: dict,
                  visibility: str, project_id) -> None:
    if node_type != "task":
        return
    if not isinstance(attrs, dict) or set(attrs) - TASK_ATTRS:
        raise LGError("タスクのattrsは assignee / due / state だけ指定できます")
    assignee = attrs.get("assignee")
    if not isinstance(assignee, str) or not assignee.strip():
        raise LGError("タスクには担当者assigneeが必要です")
    if attrs.get("state") not in TASK_STATES:
        raise LGError("タスクのstateはtodo / doing / doneのいずれかです")
    due = attrs.get("due")
    if due is not None:
        if not isinstance(due, str) or not DATE_RE.fullmatch(due):
            raise LGError("タスクのdueはYYYY-MM-DDで指定してください")
        try:
            date.fromisoformat(due)
        except ValueError as exc:
            raise LGError("タスクのdueは実在する日付で指定してください") from exc
    row = conn.execute("SELECT id, name FROM users WHERE name = ?", (assignee,)).fetchone()
    if row is None:
        raise not_found()
    target = Actor(row["id"], row["name"], "web", "restricted")
    node = {"owner_id": actor.user_id, "visibility": visibility,
            "project_id": project_id, "sensitivity": "restricted"}
    if not can_view(conn, target, node):
        raise not_found()


def make_actor(conn: sqlite3.Connection, name: str, channel: str) -> Actor:
    if channel not in CHANNELS:
        raise LGError(f"未知のチャネル: {channel}", 400)
    row = conn.execute("SELECT id FROM users WHERE name = ?", (name,)).fetchone()
    if row is None:
        raise LGError("ユーザーが見つかりません。", 401)
    return Actor(row["id"], name, channel, channel_cap(channel))


def visible_row(conn, actor: Actor, node_id: str):
    """見えるノードの行を返す。見えない・無いは同じエラー。"""
    row = find_visible(conn, actor, node_id)
    if row is None:
        raise not_found()
    return row


def find_visible(conn, actor: Actor, node_id: str):
    """見えるノードの行を返す。見えない・無いは None。"""
    row = conn.execute("SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone()
    return row if row is not None and can_view(conn, actor, row) else None


def can_view(conn, actor: Actor, node, projects: frozenset[int] | None = None) -> bool:
    """visibility を満たし、かつ sensitivity が上限以下なら閲覧可。is_admin は無関係。"""
    if SENSITIVITIES.index(node["sensitivity"]) > SENSITIVITIES.index(actor.cap):
        return False
    vis = node["visibility"]
    if vis == "private":
        return node["owner_id"] == actor.user_id
    if vis == "project":
        if node["project_id"] is None:
            return False
        projects = member_projects(conn, actor.user_id) if projects is None else projects
        return node["project_id"] in projects
    return vis == "lab"


def member_projects(conn: sqlite3.Connection, user_id: int) -> frozenset[int]:
    rows = conn.execute("SELECT project_id FROM memberships WHERE user_id = ?", (user_id,))
    return frozenset(r["project_id"] for r in rows)


def not_found() -> LGError:
    return LGError(NOT_FOUND, 404)


def strictest(values, order: tuple[str, ...], default: str) -> str:
    """order の中で最も厳しい(右側の)値。空なら default。"""
    values = list(values)
    return max(values, key=order.index) if values else default

# lib/admin.py
# ============================================================
# Usage:
# ============================================================

"""利用者・プロジェクトの管理。SQLと管理者権限の判定をここに置く。"""
import re
import secrets
import sqlite3

from lib import auth
from lib.access import Actor, LGError
from lib.db import audit

NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")


def has_users(conn: sqlite3.Connection) -> bool:
    return conn.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None


def seed_domain_setup(conn: sqlite3.Connection, actor: Actor, users: tuple[str, ...],
                      projects: tuple[str, ...], memberships: dict[str, tuple[str, ...]]) -> dict:
    require_admin(conn, actor)
    created_users = 0
    for name in users:
        validate_name(name)
        if not user_exists(conn, name):
            conn.execute("INSERT INTO users (name, password_hash) VALUES (?, ?)",
                         (name, auth.hash_password(secrets.token_urlsafe(24))))
            created_users += 1
    created_projects = 0
    for name in projects:
        name = validate_project(name)
        before = conn.total_changes
        conn.execute("INSERT OR IGNORE INTO projects (name) VALUES (?)", (name,))
        created_projects += int(conn.total_changes > before)
    for username, project_names in memberships.items():
        user = target_user(conn, username)
        for project_name in project_names:
            project = target_project(conn, project_name)
            conn.execute("INSERT OR IGNORE INTO memberships (user_id, project_id) VALUES (?, ?)",
                         (user["id"], project["id"]))
    audit(conn, actor, "seed_domains")
    return {"users_created": created_users, "projects_created": created_projects}


def user_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM users WHERE name = ?", (name,)).fetchone() is not None


def bootstrap(conn: sqlite3.Connection, name: str, password: str | None = None) -> dict:
    validate_name(name)
    if conn.execute("SELECT 1 FROM users WHERE is_admin = 1 LIMIT 1").fetchone():
        raise LGError("管理者は既に存在します", 409)
    row = conn.execute("SELECT id FROM users WHERE name = ?", (name,)).fetchone()
    if row is None:
        validate_password(password)
        conn.execute("INSERT INTO users (name, password_hash, is_admin) VALUES (?, ?, 1)",
                     (name, auth.hash_password(password)))
        row = conn.execute("SELECT id FROM users WHERE name = ?", (name,)).fetchone()
    else:
        conn.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (row["id"],))
    audit(conn, Actor(row["id"], name, "cli", "restricted"), "admin_bootstrap")
    return {"name": name, "is_admin": True}


def add_user(conn: sqlite3.Connection, actor: Actor, name: str, password: str) -> dict:
    require_admin(conn, actor)
    validate_name(name)
    validate_password(password)
    try:
        conn.execute("INSERT INTO users (name, password_hash) VALUES (?, ?)",
                     (name, auth.hash_password(password)))
    except sqlite3.IntegrityError as exc:
        raise LGError("利用者名は既に使われています", 409) from exc
    audit(conn, actor, "user_add")
    return {"name": name, "is_admin": False}


def set_password(conn: sqlite3.Connection, actor: Actor, name: str, password: str) -> dict:
    require_admin(conn, actor)
    validate_password(password)
    target = target_user(conn, name)
    conn.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                 (auth.hash_password(password), target["id"]))
    auth.delete_sessions(conn, target["id"])
    audit(conn, actor, "user_password")
    return {"name": name, "sessions_deleted": True}


def disable_user(conn: sqlite3.Connection, actor: Actor, name: str) -> dict:
    require_admin(conn, actor)
    target = target_user(conn, name)
    if target["id"] == actor.user_id:
        raise LGError("自分自身は無効化できません", 400)
    if target["is_admin"] and admin_count(conn) <= 1:
        raise LGError("最後の管理者は無効化できません", 400)
    conn.execute("UPDATE users SET password_hash = ?, is_admin = 0 WHERE id = ?",
                 (auth.hash_password(secrets.token_urlsafe(32)), target["id"]))
    auth.delete_sessions(conn, target["id"])
    audit(conn, actor, "user_disable")
    return {"name": name, "disabled": True, "sessions_deleted": True}


def add_project(conn: sqlite3.Connection, actor: Actor, name: str) -> dict:
    require_admin(conn, actor)
    name = validate_project(name)
    try:
        conn.execute("INSERT INTO projects (name) VALUES (?)", (name,))
    except sqlite3.IntegrityError as exc:
        raise LGError("プロジェクト名は既に使われています", 409) from exc
    audit(conn, actor, "project_add")
    return {"name": name}


def change_member(conn: sqlite3.Connection, actor: Actor, project: str, name: str, add: bool) -> dict:
    require_admin(conn, actor)
    target = target_user(conn, name)
    project_row = target_project(conn, project)
    try:
        if add:
            conn.execute("INSERT INTO memberships (user_id, project_id) VALUES (?, ?)",
                         (target["id"], project_row["id"]))
        else:
            deleted = conn.execute("DELETE FROM memberships WHERE user_id = ? AND project_id = ?",
                                   (target["id"], project_row["id"])).rowcount
            if deleted != 1:
                raise LGError("所属していません", 404)
    except sqlite3.IntegrityError as exc:
        raise LGError("すでに所属しています", 409) from exc
    audit(conn, actor, "member_add" if add else "member_remove")
    return {"project": project, "name": name, "member": add}


def list_users(conn: sqlite3.Connection, actor: Actor) -> dict:
    require_admin(conn, actor)
    rows = conn.execute("SELECT id, name, is_admin FROM users ORDER BY name").fetchall()
    audit(conn, actor, "user_list")
    return {"users": [{"id": r["id"], "name": r["name"], "is_admin": bool(r["is_admin"])} for r in rows]}


def list_projects(conn: sqlite3.Connection, actor: Actor) -> dict:
    require_admin(conn, actor)
    projects = conn.execute("SELECT id, name FROM projects ORDER BY name").fetchall()
    result = []
    for project in projects:
        members = conn.execute(
            "SELECT u.name FROM memberships m JOIN users u ON u.id = m.user_id "
            "WHERE m.project_id = ? ORDER BY u.name", (project["id"],)).fetchall()
        result.append({"id": project["id"], "name": project["name"],
                       "members": [row["name"] for row in members]})
    audit(conn, actor, "project_list")
    return {"projects": result}


def require_admin(conn: sqlite3.Connection, actor: Actor) -> None:
    row = conn.execute("SELECT is_admin FROM users WHERE id = ?", (actor.user_id,)).fetchone()
    if row is None or not row["is_admin"]:
        raise LGError("管理者権限が必要です", 403)


def target_user(conn: sqlite3.Connection, name: str):
    validate_name(name)
    row = conn.execute("SELECT id, name, is_admin FROM users WHERE name = ?", (name,)).fetchone()
    if row is None:
        raise LGError("利用者が見つかりません", 404)
    return row


def target_project(conn: sqlite3.Connection, name: str):
    name = validate_project(name)
    row = conn.execute("SELECT id, name FROM projects WHERE name = ?", (name,)).fetchone()
    if row is None:
        raise LGError("プロジェクトが見つかりません", 404)
    return row


def admin_count(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT count(*) FROM users WHERE is_admin = 1").fetchone()[0]


def validate_name(name: str) -> str:
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise LGError("利用者名は^[a-z][a-z0-9_-]{1,31}$で指定してください")
    return name


def validate_password(password: str | None) -> None:
    if not isinstance(password, str) or len(password) < 8:
        raise LGError("パスワードは8文字以上で指定してください")


def validate_project(name: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise LGError("プロジェクト名は空にできません")
    return name.strip()

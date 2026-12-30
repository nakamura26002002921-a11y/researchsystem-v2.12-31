# features/admin.py
# ============================================================
# Usage:
# ============================================================

"""CLI専用の利用者・プロジェクト管理。管理判定とSQLはlib.adminに委譲する。"""
import getpass
import json
import sys
from pathlib import Path

from lib import admin
from lib.access import LGError, make_actor
from lib.config import db_path
from lib.db import connect


def main(command: str, user: str | None = None, name: str | None = None,
         project: str | None = None, db: str | None = None) -> int:
    try:
        path = Path(db or db_path())
        if command == "admin-bootstrap":
            password = read_password("管理者パスワード: ") if needs_bootstrap_password(path, name) else None
            result = run_bootstrap(path, name, password)
        else:
            result = run_operation(command, path, user, name, project)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except LGError as exc:
        print(json.dumps({"error": str(exc), "status": exc.code}, ensure_ascii=False))
        return 1


def needs_bootstrap_password(path: Path, name: str) -> bool:
    conn = connect(path)
    try:
        return not admin.user_exists(conn, name)
    finally:
        conn.close()


def run_bootstrap(path: Path, name: str, password: str | None) -> dict:
    conn = connect(path)
    try:
        result = admin.bootstrap(conn, name, password)
        conn.commit()
        return result
    finally:
        conn.close()


def run_operation(command: str, path: Path, user: str, name: str | None, project: str | None) -> dict:
    conn = connect(path)
    try:
        actor = make_actor(conn, user, "cli")
        password = read_password("新しいパスワード: ") if command in ("user-add", "user-password") else None
        result = dispatch(conn, actor, command, name, project, password)
        conn.commit()
        return result
    finally:
        conn.close()


def read_password(prompt: str) -> str:
    if sys.stdin.isatty():
        first = getpass.getpass(prompt)
        second = getpass.getpass("もう一度入力してください: ")
        if first != second:
            raise LGError("パスワードが一致しません")
    else:
        first = sys.stdin.readline().rstrip("\r\n")
    admin.validate_password(first)
    return first


def dispatch(conn, actor, command: str, name: str | None, project: str | None,
             password: str | None) -> dict:
    if command == "user-add":
        return admin.add_user(conn, actor, name, password)
    if command == "user-password":
        return admin.set_password(conn, actor, name, password)
    if command == "user-disable":
        return admin.disable_user(conn, actor, name)
    if command == "project-add":
        return admin.add_project(conn, actor, project)
    if command == "member-add":
        return admin.change_member(conn, actor, project, name, True)
    if command == "member-remove":
        return admin.change_member(conn, actor, project, name, False)
    if command == "user-list":
        return admin.list_users(conn, actor)
    if command == "project-list":
        return admin.list_projects(conn, actor)
    raise LGError("管理コマンドが不正です", 400)

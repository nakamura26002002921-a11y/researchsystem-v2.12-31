# lib/backup.py
# ============================================================
# Usage:
# ============================================================

"""管理者CLI専用のSQLiteバックアップと復元。"""
import os
import sqlite3
from pathlib import Path

from lib.access import Actor, LGError
from lib.admin import require_admin
from lib.db import audit, now


def backup(conn: sqlite3.Connection, actor: Actor, output: Path) -> dict:
    require_admin(conn, actor)
    source = Path(conn.execute("PRAGMA database_list").fetchone()[2]).resolve()
    destination = _new_file(output)
    audit(conn, actor, "backup")
    conn.commit()
    try:
        with sqlite3.connect(source) as source_db, sqlite3.connect(destination) as destination_db:
            source_db.backup(destination_db)
            destination_db.execute("DELETE FROM sessions")
            _check_integrity(destination_db)
    except sqlite3.Error as exc:
        _remove_new_file(destination)
        raise LGError("バックアップに失敗しました") from exc
    os.chmod(destination, 0o600)
    return {"backup": str(destination), "sessions_removed": True, "created_at": now()}


def restore(source: Path, destination: Path) -> dict:
    source, destination = Path(source), Path(destination)
    if not source.is_file():
        raise LGError("バックアップファイルが見つかりません", 404)
    destination = _new_file(destination)
    try:
        with sqlite3.connect(f"file:{source}?mode=ro", uri=True) as source_db, sqlite3.connect(destination) as dest_db:
            _check_integrity(source_db)
            source_db.backup(dest_db)
            dest_db.execute("DELETE FROM sessions")
            _check_integrity(dest_db)
    except sqlite3.Error as exc:
        _remove_new_file(destination)
        raise LGError("復元元の整合性を確認できません") from exc
    os.chmod(destination, 0o600)
    return {"restored": str(destination), "sessions_removed": True}


def _new_file(path: Path) -> Path:
    path = Path(path)
    if path.exists():
        raise LGError("出力先のファイルが既に存在します", 409)
    if not path.parent.is_dir():
        raise LGError("出力先のディレクトリがありません")
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except OSError as exc:
        raise LGError("出力先を作成できません") from exc
    os.close(fd)
    return path


def _check_integrity(conn: sqlite3.Connection) -> None:
    result = conn.execute("PRAGMA integrity_check").fetchone()[0]
    if result != "ok":
        raise sqlite3.DatabaseError("integrity check failed")


def _remove_new_file(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass

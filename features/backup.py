# features/backup.py
# ============================================================
# Usage:
# ============================================================

"""バックアップ・復元のCLI入口。Web・AI・MCPからは呼び出さない。"""
import json
from pathlib import Path

from lib.access import LGError, make_actor
from lib.backup import backup, restore
from lib.config import db_path
from lib.db import connect


def main_backup(user: str, output: str, db: str | None = None) -> int:
    conn = connect(Path(db) if db else db_path())
    try:
        result = backup(conn, make_actor(conn, user, "cli"), Path(output))
    except LGError as exc:
        conn.rollback()
        print(json.dumps({"error": str(exc), "status": exc.code}, ensure_ascii=False))
        return 1
    finally:
        conn.close()
    print(json.dumps(result, ensure_ascii=False))
    return 0


def main_restore(source: str, destination: str) -> int:
    try:
        result = restore(Path(source), Path(destination))
    except LGError as exc:
        print(json.dumps({"error": str(exc), "status": exc.code}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0

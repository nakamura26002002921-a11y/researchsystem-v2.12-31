# features/seed.py
# ============================================================
# Usage:
# ============================================================

"""架空のシードデータを投入する(ユーザー・プロジェクト・seed/ の Markdown)。

例: python3 labgraph.py seed --reset
初期パスワードは .env か環境変数 LABGRAPH_INITIAL_PASSWORD_SATO / _SUZUKI / _TANAKA で指定(未設定なら中止)。
"""
import json
import sys
from pathlib import Path

from lib.auth import hash_password
from lib.config import ROOT, SEED_USERS, db_path, env
from lib.db import connect
from lib.importer import read_doc, run_import

PROJECTS = ("熱安定性研究", "力場検証")


def main(reset: bool) -> int:
    passwords = {n: env(f"LABGRAPH_INITIAL_PASSWORD_{n.upper()}") for n in SEED_USERS}
    missing = [f"LABGRAPH_INITIAL_PASSWORD_{n.upper()}" for n, v in passwords.items() if not v]
    if missing:
        print("初期パスワードが未設定です: " + ", ".join(missing), file=sys.stderr)
        return 2
    path = db_path()
    if path.exists():
        if not reset:
            print(f"DB が既に存在します: {path}。作り直すなら --reset を指定してください。", file=sys.stderr)
            return 2
        path.unlink()
    report = create_database(path, passwords)
    if report is None:
        remove_db_files(path)
        return 1
    print(json.dumps(report, ensure_ascii=False))
    return 0


def create_database(path: Path, passwords: dict) -> dict | None:
    """DB を作って投入する。失敗したら理由を stderr に出して None。"""
    conn = None
    try:
        conn = connect(path)
        report = seed(conn, passwords, ROOT / "seed")
        if report["errors"]:
            conn.rollback()
            print("\n".join(report["errors"]), file=sys.stderr)
            return None
        conn.commit()
        return report
    except Exception as exc:
        print(f"シードに失敗しました: {type(exc).__name__}", file=sys.stderr)
        return None
    finally:
        if conn is not None:
            conn.close()


def seed(conn, passwords: dict[str, str], seed_dir: Path) -> dict:
    ids = create_users(conn, passwords)
    create_projects(conn, ids)
    docs = [read_doc(path, owner, f"{owner}/{path.name}")
            for owner in SEED_USERS for path in sorted((seed_dir / owner).glob("*.md"))]
    return run_import(conn, docs)


def create_users(conn, passwords: dict[str, str]) -> dict[str, int]:
    return {name: conn.execute("INSERT INTO users (name, password_hash) VALUES (?, ?)",
                               (name, hash_password(passwords[name]))).lastrowid
            for name in SEED_USERS}


def create_projects(conn, user_ids: dict[str, int]) -> None:
    """sato と suzuki は両方、tanaka は片方だけに所属する。"""
    pids = [conn.execute("INSERT INTO projects (name) VALUES (?)", (n,)).lastrowid for n in PROJECTS]
    members = [(user_ids[name], pid) for name in ("sato", "suzuki") for pid in pids]
    members.append((user_ids["tanaka"], pids[0]))
    conn.executemany("INSERT INTO memberships VALUES (?, ?)", members)


def remove_db_files(path: Path) -> None:
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(path) + suffix)
        if candidate.exists():
            candidate.unlink()

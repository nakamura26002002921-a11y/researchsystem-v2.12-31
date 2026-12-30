# tests/test_seed_failure.py
# ============================================================
# Usage:
# ============================================================

import os
from pathlib import Path

import features.seed as seed_module


def run_seed_with_failure(tmp_path, failure):
    db = tmp_path / "failed.db"
    old_db = os.environ.get("LABGRAPH_DB")
    old_passwords = {name: os.environ.get(name) for name in (
        "LABGRAPH_INITIAL_PASSWORD_SATO", "LABGRAPH_INITIAL_PASSWORD_SUZUKI", "LABGRAPH_INITIAL_PASSWORD_TANAKA")}
    os.environ["LABGRAPH_DB"] = str(db)
    os.environ.update({"LABGRAPH_INITIAL_PASSWORD_SATO": "a", "LABGRAPH_INITIAL_PASSWORD_SUZUKI": "b", "LABGRAPH_INITIAL_PASSWORD_TANAKA": "c"})
    original_seed = seed_module.seed
    seed_module.seed = failure
    try:
        return seed_module.main(reset=True), db
    finally:
        if old_db is None:
            os.environ.pop("LABGRAPH_DB", None)
        else:
            os.environ["LABGRAPH_DB"] = old_db
        for name, value in old_passwords.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        seed_module.seed = original_seed


def test_seed_error_removes_database_files(tmp_path):
    def fail(conn, passwords, seed_dir):
        return {"errors": ["再現用"]}

    code, db = run_seed_with_failure(tmp_path, fail)
    assert code == 1
    assert not any(Path(str(db) + suffix).exists() for suffix in ("", "-wal", "-shm"))


def test_seed_exception_removes_database_files(tmp_path):
    def fail(conn, passwords, seed_dir):
        raise RuntimeError("再現用")

    code, db = run_seed_with_failure(tmp_path, fail)
    assert code == 1
    assert not any(Path(str(db) + suffix).exists() for suffix in ("", "-wal", "-shm"))

# lib/db.py
# ============================================================
# Usage:
# ============================================================

"""SQLite 接続とテーブル定義、ID 生成、監査ログ。"""
import json
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL, is_admin INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS projects (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS memberships (
  user_id INTEGER NOT NULL REFERENCES users(id),
  project_id INTEGER NOT NULL REFERENCES projects(id),
  PRIMARY KEY (user_id, project_id));
CREATE TABLE IF NOT EXISTS nodes (
  id TEXT PRIMARY KEY, type TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '',
  project_id INTEGER REFERENCES projects(id),
  owner_id INTEGER NOT NULL REFERENCES users(id),
  visibility TEXT NOT NULL CHECK (visibility IN ('private','project','lab')),
  sensitivity TEXT NOT NULL CHECK (sensitivity IN ('public','internal','restricted')),
  status TEXT NOT NULL DEFAULT 'active', attrs_json TEXT NOT NULL DEFAULT '{}',
  version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  CHECK (visibility <> 'project' OR project_id IS NOT NULL));
CREATE UNIQUE INDEX IF NOT EXISTS nodes_import_key
  ON nodes(owner_id, json_extract(attrs_json, '$.import_key'))
  WHERE json_extract(attrs_json, '$.import_key') IS NOT NULL;
CREATE TABLE IF NOT EXISTS node_revisions (
  node_id TEXT NOT NULL REFERENCES nodes(id), version INTEGER NOT NULL,
  snapshot_json TEXT NOT NULL, edited_by INTEGER NOT NULL, edited_at TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '', channel TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (node_id, version));
CREATE TABLE IF NOT EXISTS edges (
  id TEXT PRIMARY KEY, src_id TEXT NOT NULL REFERENCES nodes(id), type TEXT NOT NULL,
  dst_id TEXT NOT NULL REFERENCES nodes(id), note TEXT NOT NULL DEFAULT '',
  created_by INTEGER NOT NULL, created_at TEXT NOT NULL, UNIQUE (src_id, type, dst_id));
CREATE TABLE IF NOT EXISTS proposals (
  id TEXT PRIMARY KEY, requested_by INTEGER NOT NULL, payload_json TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
  created_at TEXT NOT NULL, decided_at TEXT);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL, actor_id INTEGER NOT NULL, channel TEXT NOT NULL,
  action TEXT NOT NULL, node_ids_json TEXT NOT NULL DEFAULT '[]');
CREATE VIRTUAL TABLE IF NOT EXISTS nodes_fts USING fts5(
  title, body, content='nodes', content_rowid='rowid', tokenize='trigram');
CREATE TRIGGER IF NOT EXISTS nodes_ai AFTER INSERT ON nodes BEGIN
  INSERT INTO nodes_fts(rowid, title, body) VALUES (new.rowid, new.title, new.body); END;
CREATE TRIGGER IF NOT EXISTS nodes_au AFTER UPDATE ON nodes BEGIN
  INSERT INTO nodes_fts(nodes_fts, rowid, title, body) VALUES ('delete', old.rowid, old.title, old.body);
  INSERT INTO nodes_fts(rowid, title, body) VALUES (new.rowid, new.title, new.body); END;
"""


def connect(path: Path) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")  # 複数のツールプロセスが同時に書いても待つ
    conn.executescript(SCHEMA_SQL)
    return conn


def new_id(conn: sqlite3.Connection, prefix: str, table: str) -> str:
    """N- / E- / P- + 大文字16進6桁のランダムID。連番は非公開ノードの存在を推測させるため使わない。"""
    while True:
        candidate = f"{prefix}-{secrets.randbits(24):06X}"
        if conn.execute(f"SELECT 1 FROM {table} WHERE id = ?", (candidate,)).fetchone() is None:
            return candidate


def audit(conn: sqlite3.Connection, actor, action: str, node_ids=()) -> None:
    """監査ログ。本文・パスワード・トークンは記録しない。"""
    conn.execute(
        "INSERT INTO audit_log (ts, actor_id, channel, action, node_ids_json) VALUES (?,?,?,?,?)",
        (now(), actor.user_id, actor.channel, action, json.dumps(list(node_ids))),
    )


def node_origin(conn: sqlite3.Connection, node_id: str) -> str:
    """版1の理由から、提案由来か人の作成かを導出する。"""
    row = conn.execute(
        "SELECT reason FROM node_revisions WHERE node_id=? AND version=1", (node_id,)
    ).fetchone()
    return "ai" if row is not None and row["reason"].startswith("proposal ") else "human"


def key_to_id(db: Path) -> dict:
    """評価の採点専用: {"owner:import_key": 記録ID}(読み取り専用)。
    権限を見ないので、画面や AI に返す経路では使わない。"""
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT n.id, u.name, json_extract(n.attrs_json, '$.import_key') "
            "FROM nodes n JOIN users u ON u.id = n.owner_id "
            "WHERE json_extract(n.attrs_json, '$.import_key') IS NOT NULL").fetchall()
    finally:
        conn.close()
    return {f"{name}:{key}": nid for nid, name, key in rows}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

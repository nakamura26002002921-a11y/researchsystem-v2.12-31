# lib/auth.py
# ============================================================
# Usage:
# ============================================================

"""パスワードとセッション。Web ログイン専用。"""
import hashlib
import hmac
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from lib.db import now

SESSION_DAYS = 7
_N, _R, _P = 2**14, 8, 1


def change_password(conn: sqlite3.Connection, user_id: int, current: str, new: str) -> str | None:
    if len(new) < 8:
        return "新しいパスワードは8文字以上で指定してください"
    row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None or not verify_password(current, row["password_hash"]):
        return "現在のパスワードが正しくありません"
    conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(new), user_id))
    return None


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${salt.hex()}${_scrypt(password, salt).hex()}"


# ---------- パスワード ----------
def authenticate(conn: sqlite3.Connection, name: str, password: str) -> int | None:
    row = conn.execute("SELECT id, password_hash FROM users WHERE name = ?", (name,)).fetchone()
    ok = verify_password(password, row["password_hash"] if row else _DUMMY)
    return row["id"] if row and ok else None


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, digest = stored.split("$")
        return scheme == "scrypt" and hmac.compare_digest(
            _scrypt(password, bytes.fromhex(salt)), bytes.fromhex(digest)
        )
    except ValueError:
        return False


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)


# ---------- セッション ----------
def create_session(conn: sqlite3.Connection, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)).isoformat(timespec="seconds")
    conn.execute("INSERT INTO sessions VALUES (?,?,?)", (_digest(token), user_id, expires))
    return token


def session_user(conn: sqlite3.Connection, token: str):
    if not token:
        return None
    return conn.execute(
        "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token_hash = ? AND s.expires_at > ?",
        (_digest(token), now()),
    ).fetchone()


def delete_session(conn: sqlite3.Connection, token: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_digest(token),))


def delete_sessions(conn: sqlite3.Connection, user_id: int, keep_token: str | None = None) -> None:
    if keep_token:
        conn.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash <> ?",
                     (user_id, _digest(keep_token)))
    else:
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


_DUMMY = hash_password("dummy")  # 存在しないユーザーでも同じ計算時間にする

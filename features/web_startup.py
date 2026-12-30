# features/web_startup.py
# ============================================================
# Usage:
# ============================================================

"""Web サーバー起動前の設定確認。問題があれば起動を止める。"""
import sys

from features.llm import assert_private_url, external_llm_error, is_external_llm
from lib.admin import has_users
from lib.config import db_path, env
from lib.db import connect


def check_startup() -> None:
    """起動前の確認。パスワードの値は出力しない(変数名だけ示す)。"""
    path = db_path()
    if path.exists():
        conn = connect(path)
        try:
            if not has_users(conn):
                sys.exit("DBに利用者がいないため起動しません")
        finally:
            conn.close()
    if env("LLM_MODE", "mock") == "openai":
        try:
            assert_private_url(env("LLM_BASE_URL", "http://127.0.0.1:8000/v1"))
        except ValueError as exc:
            sys.exit(str(exc))
    policy_error = external_llm_error()
    if policy_error:
        sys.exit(policy_error)
    if is_external_llm():
        print("警告: 外部LLM(架空データ専用)へ質問と記録本文を送信します。", file=sys.stderr)
    if env("LABGRAPH_AGENT_MAX_SENSITIVITY", "internal") == "restricted":
        print("警告: LABGRAPH_AGENT_MAX_SENSITIVITY=restricted です。エージェント経路で restricted の記録を返せます。",
              file=sys.stderr)

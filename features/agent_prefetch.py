# features/agent_prefetch.py
# ============================================================
# Usage:
# ============================================================

"""質問開始時の任意の検索事前実行を組み立てる。実行は agent.py が行う。"""
import json


def make_prefetch_call(question, enabled, history_present, allowed, keyword_func):
    """条件を満たすときだけ search_nodes の擬似ツール呼び出しを返す。"""
    if not enabled or history_present or "search_nodes" not in allowed:
        return None
    query = keyword_func(question)
    if not query:
        return None
    return {"id": "prefetch-0", "name": "search_nodes",
            "arguments": json.dumps({"q": query}, ensure_ascii=False)}

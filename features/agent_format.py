# features/agent_format.py
# ============================================================
# Usage:
# ============================================================

"""エージェントのID収集とツール結果の整形。"""
import re


NODE_ID = re.compile(r"N-[0-9A-Za-z]+", re.IGNORECASE)


def collect_node_ids(obj, found: set) -> None:
    """結果に含まれる記録ID(id キーが N- で始まるもの)を集める。"""
    if isinstance(obj, dict):
        if isinstance(obj.get("id"), str) and NODE_ID.fullmatch(obj["id"]):
            found.add(obj["id"].upper())
        obj = list(obj.values())
    if isinstance(obj, list):
        for value in obj:
            collect_node_ids(value, found)


def truncate(obj, limit: int):
    """ツール結果の本文だけを上限で切る。"""
    if isinstance(obj, list):
        return [truncate(x, limit) for x in obj]
    if not isinstance(obj, dict):
        return obj
    out = {key: truncate(value, limit) for key, value in obj.items()}
    if isinstance(out.get("body"), str) and len(out["body"]) > limit:
        out["body"] = out["body"][:limit] + "…(以降省略)"
        out["body_truncated"] = True
    return out

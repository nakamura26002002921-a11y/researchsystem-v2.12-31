# features/agent_evidence.py
# ============================================================
# Usage:
# ============================================================

"""検索結果に、権限で絞られた来歴の根拠を添える。"""
import re


BOUNDARY = re.compile(r"(?<=[0-9])(?=[A-Za-z])|(?<=[A-Za-z])(?=[0-9])")


def resolve_trace(call, user: str, params: dict, node_id_pattern) -> dict | list:
    """記録IDでなければ検索し、検索結果と来歴根拠を返す。"""
    node_id = str(params.get("id", ""))
    if node_id_pattern.fullmatch(node_id):
        return call("trace", user, params)
    found = call("search", user, {"q": node_id})
    if not isinstance(found, list):
        return found
    hits, related = enrich_search(call, user, {"q": node_id}, found)
    return {"search": hits, "related": related}


def enrich_search(call, user: str, params: dict, result: list) -> tuple[list, list[dict]]:
    """検索0件の表記ゆれを補い、上位3件の来歴から重複しない根拠を作る。"""
    result = retry_spaced_search(call, user, params, result)
    return result, related_nodes(call, user, result[:3])


def retry_spaced_search(call, user: str, params: dict, result: list) -> list:
    """数字と英字の境目がある検索だけ、空白を入れて1回再検索する。"""
    if result:
        return result
    query = params.get("q", "")
    spaced = BOUNDARY.sub(" ", query)
    if spaced == query:
        return result
    retry = {**params, "q": spaced}
    found = call("search", user, retry)
    return found if isinstance(found, list) else result


def related_nodes(call, user: str, roots: list[dict]) -> list[dict]:
    """来歴の根ノードを除き、必要な表示項目だけをID順序で重複排除する。"""
    related, seen = [], set()
    for root in roots:
        root_id = root.get("id")
        traced = call("trace", user, {"id": root_id, "direction": "why", "depth": 2})
        if not isinstance(traced, dict):
            continue
        for node in traced.get("nodes", [])[1:]:
            if not isinstance(node, dict) or node.get("id") in seen:
                continue
            seen.add(node.get("id"))
            related.append({key: node.get(key) for key in ("id", "title", "type", "via", "from")})
    return related

# features/eval_scoring.py
# ============================================================
# Usage:
# ============================================================

"""評価結果の採点と集計。"""


def score_result(result: dict, item: dict, mapping: dict) -> dict:
    """1問を採点する。"""
    if "error" in result:
        return {"recall": 0.0, "missing_ids": [], "unverified": [],
                "error": result["error"], "no_record_ok": False,
                "recall_included": not item.get("no_record"), "wrong_citation_count": 0}
    citations = set(result.get("citations", []))
    unverified = sorted(result.get("unverified", []))
    if item.get("no_record"):
        ok = "記録が見つかりません" in result.get("answer", "") and not citations
        return {"recall": 1.0 if ok else 0.0, "missing_ids": [],
                "unverified": unverified, "error": None, "no_record_ok": ok,
                "recall_included": False, "wrong_citation_count": len(unverified)}
    expect = {mapping[key] for key in item["expect"]}
    missing = sorted(expect - citations)
    return {"recall": len(expect & citations) / len(expect), "missing_ids": missing,
            "unverified": unverified, "error": None, "no_record_ok": False,
            "recall_included": True, "wrong_citation_count": len(unverified)}


def summarize_scores(scores: list[dict]) -> dict:
    """score_result の一覧を集計する。"""
    recalls = [score["recall"] for score in scores if score["recall_included"]]
    times = [score["elapsed_seconds"] for score in scores]
    return {"recall_mean": sum(recalls) / len(recalls) if recalls else 0.0,
            "wrong_citation_count": sum(score["wrong_citation_count"] for score in scores),
            "no_record_ok": sum(bool(score["no_record_ok"]) for score in scores),
            "tool_call_question_count": sum(any(not tool.get("prefetch") for tool in score.get("tools", []))
                                             for score in scores),
            "response_seconds_mean": sum(times) / len(times) if times else 0.0,
            "response_seconds_total": sum(times), "errors": sum(bool(score["error"]) for score in scores)}

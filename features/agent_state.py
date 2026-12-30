# features/agent_state.py
# ============================================================
# Usage:
# ============================================================

"""エージェント1回分の状態と会話履歴の復元。"""
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Session:
    """1回の質問の途中経過。"""
    user: str
    call: Callable
    allowed: list
    messages: list = field(default_factory=list)
    seen: set = field(default_factory=set)
    history_dropped: bool = False
    tool_log: list = field(default_factory=list)
    proposals: list = field(default_factory=list)
    llm_calls: int = 0
    errors_in_row: int = 0
    nudged: bool = False
    llm_retried: bool = False


def restore_history(session: Session, history) -> None:
    """前の会話を引き継ぐ。見えなくなった記録が1つでもあれば履歴ごと捨てる。"""
    if not history or not history.get("messages"):
        return
    ids = history.get("source_ids", [])
    still = session.call("visible", session.user, {"ids": ids}).get("visible", []) if ids else []
    if set(still) == set(ids):
        session.messages, session.seen = list(history["messages"]), set(ids)
    else:
        session.history_dropped = True


def build_result(session: Session, answer: str | None, node_id_pattern) -> dict:
    if answer is None:
        answer = "調査を完了できませんでした(手順の上限またはエラー)。質問を言い換えて試してください。"
    cited = list(dict.fromkeys(match.upper() for match in node_id_pattern.findall(answer)))
    return {"answer": answer,
            "citations": [item for item in cited if item in session.seen],
            "unverified": [item for item in cited if item not in session.seen],
            "tools": session.tool_log, "proposals": session.proposals, "llm_calls": session.llm_calls,
            "history_dropped": session.history_dropped,
            "history": {"messages": session.messages, "source_ids": sorted(session.seen)}}

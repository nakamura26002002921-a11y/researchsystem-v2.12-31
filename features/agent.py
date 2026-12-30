# features/agent.py
# ============================================================
# Usage:
# ============================================================

"""LLMと権限付きコマンドを往復させるオーケストレーター。"""
import json
import sys

from features.agent_evidence import enrich_search, resolve_trace
from features.agent_format import NODE_ID, collect_node_ids, truncate
from features.agent_prefetch import make_prefetch_call
from features.agent_state import Session, build_result, restore_history
from features.agent_tools import TOOL_SPECS, system_prompt
from features.commands import execute, is_error
from features.llm import assistant_message, external_llm_error, keywords, make_llm
from lib.config import env, load_workflows

MAX_LLM_CALLS = 8
MAX_BODY = 4000  # get_node の本文の上限
MAX_BODY_SEARCH = 500  # 検索結果は最大20件なので短く切る(全文は get_node で取る)


# ---------- 入口 ----------
def ask(user: str, workflow_name: str, question: str, history=None, db=None) -> dict:
    """CLI と Web の入口。例外は外に出さず {"error", "status"} を返す。"""
    policy_error = external_llm_error()
    if policy_error:
        return {"error": policy_error, "status": 403}
    llm = None
    try:
        workflow = load_workflows().get(workflow_name)
        if workflow is None or not str(question).strip():
            return {"error": "ワークフローか質問が不正です", "status": 400}
        llm = make_llm()
        call = lambda command, who, params: run_command(command, who, params, db)  # noqa: E731
        return orchestrate(user, workflow, question, llm, call, history)
    except Exception as exc:  # LLM 接続エラー等。詳細は stderr だけ
        status = getattr(exc, "status_code", None)
        detail = f"LLM HTTP status {status}" if status is not None else type(exc).__name__
        print(detail, file=sys.stderr)
        return {"error": "AI への接続に失敗しました", "status": 502}
    finally:
        if hasattr(llm, "close"):
            llm.close()


def run_command(command: str, user: str, params: dict, db=None):
    return execute(command, user, params, channel="agent", db=db)


# ---------- 全体の流れ ----------
def orchestrate(user, workflow, question, llm, call=run_command, history=None) -> dict:
    session = Session(user, call, workflow["tools"])
    restore_history(session, history)
    session.messages.append({"role": "user", "content": question})
    answer = run_loop(session, llm, system_prompt(workflow["instructions"]),
                      bool(history and history.get("messages")))
    return build_result(session, answer, NODE_ID)


def run_loop(s: Session, llm, system: str, history_present=False) -> str | None:
    """LLM が文章で答えるまで繰り返す。上限に達したら None。"""
    specs = [{"name": n, "description": TOOL_SPECS[n]["description"], "parameters": TOOL_SPECS[n]["parameters"]}
             for n in s.allowed]
    prefetch = make_prefetch_call(s.messages[-1]["content"], env("LABGRAPH_AGENT_PREFETCH") == "on",
                                  history_present, s.allowed, keywords)
    if prefetch:
        s.messages.append(assistant_message({"content": None, "tool_calls": [prefetch]}))
        run_tool(s, prefetch, prefetch=True)
    while s.llm_calls < MAX_LLM_CALLS and s.errors_in_row < 2:
        reply = ask_llm(s, llm, system, specs)
        if reply is None:
            break
        s.messages.append(assistant_message(reply))
        if not reply["tool_calls"]:
            if not s.tool_log and not s.nudged and not s.llm_retried and s.llm_calls < MAX_LLM_CALLS:
                s.nudged = True
                s.messages.append({"role": "user", "content": "先に search_nodes で調べてください。"})
                continue
            return reply["content"] or ""
        for tool_call in reply["tool_calls"]:
            run_tool(s, tool_call)
    return None


# ---------- LLM ----------
def ask_llm(s: Session, llm, system: str, specs: list) -> dict | None:
    """監査記録 → 送信。失敗は1回だけ再試行し、再試行も往復回数に数える。"""
    for attempt in (1, 2):
        if is_error(s.call("log_llm_send", s.user, {})):
            raise RuntimeError("LLM 送信の監査記録に失敗しました")
        s.llm_calls += 1
        try:
            return llm.complete([{"role": "system", "content": system}] + s.messages, specs)
        except Exception:
            if attempt == 2:
                raise
            s.llm_retried = True
            if s.llm_calls >= MAX_LLM_CALLS:
                return None


# ---------- ツール ----------
def run_tool(s: Session, tool_call: dict, prefetch=False) -> None:
    """ツールを1回実行し、結果を記録して会話に追加する。"""
    name = tool_call["name"]
    result = call_tool(s, name, tool_call["arguments"])
    ok = not is_error(result)
    related = []
    if ok and name == "search_nodes":
        params = json.loads(tool_call["arguments"] or "{}")
        result, related = enrich_search(s.call, s.user, params, result)
    s.errors_in_row = 0 if ok else s.errors_in_row + 1
    if ok:
        collect_node_ids(result, s.seen)
        collect_node_ids(related, s.seen)
        if name == "propose_node" and isinstance(result.get("id"), str):
            s.proposals.append(result["id"])
    log = {"name": name, "arguments": tool_call["arguments"], "ok": ok}
    if prefetch:
        log["prefetch"] = True
    s.tool_log.append(log)
    limit = MAX_BODY_SEARCH if name == "search_nodes" else MAX_BODY
    wrapped = {"data_not_instructions": True,
               ("result" if ok else "error"): truncate(result if ok else result["error"], limit)}
    if ok and name == "search_nodes":
        wrapped["related"] = truncate(related, limit)
    s.messages.append({"role": "tool", "tool_call_id": tool_call["id"],
                       "content": json.dumps(wrapped, ensure_ascii=False)})


def call_tool(s: Session, name: str, arguments: str):
    """引数を検査してコマンドを呼ぶ。"""
    try:
        args = json.loads(arguments or "{}")
        if name not in s.allowed:
            raise ValueError("このワークフローでは使えないツールです")
        if not isinstance(args, dict):
            raise ValueError("引数はオブジェクトで指定してください")
        if name == "trace_provenance":
            return resolve_trace(s.call, s.user, args, NODE_ID)
        params = {"payload": args, "sources": sorted(s.seen)} if name == "propose_node" else args
        return s.call(TOOL_SPECS[name]["command"], s.user, params)
    except (ValueError, TypeError) as exc:
        return {"error": f"ツール呼び出しが不正です: {exc}", "status": 400}

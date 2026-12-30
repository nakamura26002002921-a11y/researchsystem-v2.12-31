# features/evaluate.py
# ============================================================
# Usage:
# ============================================================

"""評価質問を実行し、根拠の再現率と誤引用を測る。"""
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from features.agent import orchestrate, run_command
from features.agent_format import collect_node_ids
from features.agent_tools import agent_options
from features.eval_helpers import UsageLLM
from features.eval_questions import FRESH, FRESH2, HELDOUT, QUESTIONS, STANDARD2
from features.eval_report import print_row, print_summary, save_report
from features.eval_scoring import score_result, summarize_scores
from features.llm import external_llm_error, make_llm
from lib.config import db_path, env, load_workflows
from lib.db import key_to_id


# ---------- 全体の流れ ----------
def run(user: str = "suzuki", workflow: str = "explain_decision", db=None, out=None,
        trace: bool = False, commit: str = "unknown", limit: int | None = None,
        question_set: str = "standard") -> int:
    user = user or "suzuki"
    db = Path(db or db_path())
    if not db.exists():
        print(f"DB がありません: {db}。先に labgraph.py seed を実行してください。", file=sys.stderr)
        return 1
    if workflow not in load_workflows():
        print(f"ワークフローがありません: {workflow}", file=sys.stderr)
        return 1
    if limit is not None and limit < 1:
        print("--limit は1以上で指定してください", file=sys.stderr)
        return 1
    mode = env("LLM_MODE", "mock")
    print(f"LLM_MODE={mode} / user={user} / workflow={workflow}")
    policy_error = external_llm_error()
    if policy_error:
        print(policy_error, file=sys.stderr)
        return 1
    if mode == "mock":
        print("注意: モックの数値は LLM の性能ではありません(配管の確認)。")

    question_sets = {"standard": QUESTIONS, "standard2": STANDARD2,
                     "heldout": HELDOUT, "fresh": FRESH, "fresh2": FRESH2}
    if question_set not in question_sets:
        print(f"評価セットがありません: {question_set}", file=sys.stderr)
        return 1
    selected = question_sets[question_set]
    questions = selected[:limit] if limit is not None else selected
    mapping = key_to_id(db)
    rows = []
    for number, item in enumerate(questions, 1):
        row = evaluate_question(user, workflow, item, db, mapping, trace)
        print_row(number, row, item)
        rows.append(row)
    summary = summarize_scores([row["score"] for row in rows])
    print_summary(summary, questions)

    header = {"agent_options": agent_options(), "timestamp": datetime.now(timezone.utc).isoformat(),
              "llm_mode": mode, "llm_model": env("LLM_MODEL", "local-model"),
              "user": user, "workflow": workflow}
    header["question_set"] = question_set
    if trace:
        header["git_commit"] = commit
    else:
        header["mock_notice"] = "モックの数値は LLM の性能ではなく、ツール接続と採点処理の確認値です。" if mode == "mock" else None
    report = {**header, "question_count": len(questions),
              "questions": [row["record"] for row in rows], "summary": summary}
    prefix = "trace-eval" if trace else "eval"
    path = Path(out) if out else db.parent / f"{prefix}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    save_report(path, report)
    return 1 if summary["errors"] else 0


def run_domain(user, db=None, out=None, trace: bool = False, commit: str = "unknown",
               limit: int | None = None, questions: list[dict] | None = None,
               question_set: str = "domain") -> int:
    """固定された分野質問を、質問ごとの利用者で評価する。"""
    if user is not None:
        print("--set domain では --user を指定できません", file=sys.stderr)
        return 1
    if limit is not None and limit < 1:
        print("--limit は1以上で指定してください", file=sys.stderr)
        return 1
    db = Path(db or db_path())
    if not db.exists():
        print(f"DB がありません: {db}。先に seed と seed-domains を実行してください", file=sys.stderr)
        return 1
    questions = list(questions or [])
    mapping = key_to_id(db)
    expected = {key for item in questions for key in item.get("expect", [])}
    if expected - mapping.keys():
        print("分野データがありません。先に `labgraph.py seed-domains` を実行してください", file=sys.stderr)
        return 1
    mode = env("LLM_MODE", "mock")
    policy_error = external_llm_error()
    if policy_error:
        print(policy_error, file=sys.stderr)
        return 1
    selected = questions[:limit] if limit is not None else questions
    rows = []
    for number, item in enumerate(selected, 1):
        row = evaluate_question(item["user"], "explain_decision", item, db, mapping, trace)
        print_row(number, row, item)
        rows.append(row)
    domains = {}
    for domain in dict.fromkeys(item["domain"] for item in selected):
        domain_rows = [row["score"] for item, row in zip(selected, rows) if item["domain"] == domain]
        summary = summarize_scores(domain_rows)
        summary["no_record_total"] = sum(item.get("no_record", False) for item in selected
                                          if item["domain"] == domain)
        summary["e1_pass"] = (summary["recall_mean"] >= 0.75
                               and summary["wrong_citation_count"] <= 1
                               and summary["no_record_ok"] >= 3)
        domains[domain] = summary
        print(f"分野 {domain}: 再現率 {summary['recall_mean']:.0%} / "
              f"誤引用 {summary['wrong_citation_count']} / "
              f"記録なし {summary['no_record_ok']}/{summary['no_record_total']} / "
              f"E1 {'合格' if summary['e1_pass'] else '不合格'}")
    summary = summarize_scores([row["score"] for row in rows])
    report = {"agent_options": agent_options(), "timestamp": datetime.now(timezone.utc).isoformat(),
              "llm_mode": mode, "llm_model": env("LLM_MODEL", "local-model"),
              "question_set": question_set, "question_count": len(selected), "domains": domains,
              "questions": [row["record"] for row in rows], "summary": summary}
    if trace:
        report["git_commit"] = commit
    else:
        report["mock_notice"] = "モックの数値は LLM の性能ではなく、ツール接続と採点処理の確認値です。" \
            if mode == "mock" else None
    prefix = question_set.replace("-", "_")
    path = Path(out) if out else db.parent / f"eval-{prefix}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    save_report(path, report)
    return 1 if summary["errors"] else 0


# ---------- 1問ぶん ----------
def evaluate_question(user, workflow, item, db, mapping, trace: bool) -> dict:
    """戻り値: {"score": 採点, "record": 保存する内容}"""
    log = {"tool_results": [], "llm_usage": []} if trace else None
    result, elapsed = ask(user, workflow, item["q"], db, log)
    score = score_result(result, item, mapping)
    score.update(elapsed_seconds=elapsed, tools=result.get("tools", []))
    record = {"question": item["q"], "recall": score["recall"], "missing_ids": score["missing_ids"],
              "unverified": score["unverified"], "elapsed_seconds": elapsed, "error": score["error"]}
    if trace:
        record.update(
            expected_ids=[mapping[key] for key in item["expect"]],
            tool_calls=[{"name": t.get("name"), "arguments": _json_or_text(t.get("arguments")),
                         "prefetch": bool(t.get("prefetch"))}
                        for t in score["tools"]],
            answer=result.get("answer"), citations=result.get("citations", []), **log,
            no_record_ok=score["no_record_ok"], recall_included=score["recall_included"],
            wrong_citation_count=score["wrong_citation_count"])
    else:
        record.update(tools=[t.get("name") for t in score["tools"]], llm_calls=result.get("llm_calls", 0),
                      prefetch=any(t.get("prefetch") for t in score["tools"]))
    return {"score": score, "record": record}


def ask(user: str, workflow: str, question: str, db: Path, log: dict | None = None) -> tuple[dict, float]:
    """AI に1問聞き、(結果, 秒) を返す。log を渡すとツールの入出力と使用量を追記する。"""
    def call(command, who, params):
        result = run_command(command, who, params, db)
        if log is not None:
            log["tool_results"].append(describe_call(command, params, result))
        return result

    llm = None
    start = time.monotonic()
    try:
        llm = make_llm()
        if log is not None:
            llm = UsageLLM(llm, log["llm_usage"])
        result = orchestrate(user, load_workflows()[workflow], question, llm, call)
    except Exception as exc:
        result = {"error": f"{type(exc).__name__}: {exc}"}
    finally:
        if hasattr(llm, "close"):
            llm.close()
    return result, time.monotonic() - start


def describe_call(command: str, params: dict, result) -> dict:
    returned = set()
    collect_node_ids(result, returned)
    entry = {"script": command, "arguments": params, "returned_ids": sorted(returned)}
    if command == "search" and isinstance(result, list):
        entry["result_count"] = len(result)
    if isinstance(result, dict) and "error" in result:
        entry["error"] = result["error"]
    return entry


def _json_or_text(value):
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return value

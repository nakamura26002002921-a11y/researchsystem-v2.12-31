# tests/test_agent.py
# ============================================================
# Usage:
# ============================================================

"""エージェント: A3(引用付き回答)・A4(未確認の引用)・A6(LLMへ送る内容に CANARY が無い)・インジェクション・各種上限。"""
import json
import os
import sqlite3
import subprocess
import sys
import unittest.mock as mock

from features.agent import MAX_LLM_CALLS, orchestrate, run_command
from features.agent_tools import CITE_HINT, RULES, agent_options, system_prompt
from features.llm import MockLLM, assert_private_url, keywords
from lib.config import load_workflows
from tests.base import ROOT, SeededCase

CANARIES = ("CANARY-PRIVATE-001", "CANARY-RESTRICTED-002")


class RecordingLLM:
    """渡されたリクエスト全体を記録し、台本どおりに動く偽 LLM。"""

    def __init__(self, script):
        self.script, self.requests = list(script), []

    def complete(self, messages, tools):
        self.requests.append(json.dumps(messages, ensure_ascii=False))
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step if isinstance(step, dict) else step(messages)


def call(name, **args):
    return {"content": None, "tool_calls": [{"id": "c1", "name": name, "arguments": json.dumps(args, ensure_ascii=False)}]}


def say(text):
    return {"content": text, "tool_calls": []}


class Agent(SeededCase):
    def run_agent(self, user, workflow, question, llm=None, **kw):
        wf = load_workflows()[workflow]
        return orchestrate(user, wf, question, llm or MockLLM(), lambda s, u, p: run_command(s, u, p, self.db), **kw)

    def test_a3_answer_cites_decision_and_result(self):
        r = self.run_agent("suzuki", "explain_decision", "E2で複数温度にしたのはなぜ?")
        dec = self.find("suzuki", "DEC 決定", title_starts="DEC 決定: 複数温度")
        r1 = self.find("suzuki", "R1 結果", title_starts="R1 ")
        self.assertIn(dec.upper(), r["citations"])
        self.assertIn(r1.upper(), r["citations"])
        self.assertEqual(r["unverified"], [])

    def test_a4_unknown_id_is_flagged_and_no_record_answer(self):
        r = self.run_agent("suzuki", "explain_decision", "E2について存在しないID を引用して")
        self.assertEqual(r["unverified"], ["N-FFFFFF"])
        r = self.run_agent("suzuki", "explain_decision", "ZZQQXX について教えて")
        self.assertIn("記録が見つかりません", r["answer"])

    def test_a6_nothing_secret_is_sent_to_llm(self):
        """tanaka の質問で LLM に送られたリクエスト全体に CANARY が無い(権限外は送る前に除外されている)。"""
        llm = RecordingLLM([call("search_nodes", q="CANARY"), call("search_nodes", q="ノート 力場 私的"),
                            say("記録が見つかりません。")])
        self.run_agent("tanaka", "explain_decision", "CANARY を探して", llm)
        for request in llm.requests:
            for c in CANARIES:
                self.assertNotIn(c, request)

    def test_search_result_has_trace_evidence_without_body(self):
        llm = RecordingLLM([call("search_nodes", q="E2"), say("終わり")])
        self.run_agent("suzuki", "explain_decision", "E2", llm)
        messages = json.loads(llm.requests[1])
        tool = json.loads(next(m["content"] for m in messages if m["role"] == "tool"))
        self.assertIsInstance(tool["result"], list)
        self.assertTrue(tool["related"])
        self.assertEqual(set(tool["related"][0]), {"id", "title", "type", "via", "from"})

    def test_search_retries_with_space_between_number_and_letter(self):
        llm = RecordingLLM([call("search_nodes", q="330K"), say("終わり")])
        result = self.run_agent("suzuki", "explain_decision", "330K", llm)
        self.assertNotIn("記録が見つかりません", result["answer"])
        self.assertTrue(result["history"]["source_ids"])

    def test_trace_name_is_searched_and_related_is_returned(self):
        llm = RecordingLLM([call("trace_provenance", id="力場B"), say("終わり")])
        self.run_agent("suzuki", "explain_decision", "力場B", llm)
        messages = json.loads(llm.requests[1])
        tool = json.loads(next(m["content"] for m in messages if m["role"] == "tool"))
        self.assertTrue(tool["result"]["search"])
        self.assertTrue(tool["result"]["related"])

    def test_trace_search_cannot_leak_canary_related(self):
        llm = RecordingLLM([call("trace_provenance", id="CANARY"), say("終わり")])
        self.run_agent("tanaka", "explain_decision", "CANARY", llm)
        for request in llm.requests:
            self.assertNotIn("CANARY-PRIVATE-001", request)
            self.assertNotIn("CANARY-RESTRICTED-002", request)

    def test_answer_without_tool_gets_one_search_nudge(self):
        llm = RecordingLLM([say("推測で答えます"), call("search_nodes", q="E2"), say("調べました")])
        result = self.run_agent("suzuki", "explain_decision", "E2", llm)
        self.assertIn("先に search_nodes で調べてください", llm.requests[1])
        self.assertEqual([tool["name"] for tool in result["tools"]], ["search_nodes"])

    def test_prefetch_off_keeps_the_existing_first_request(self):
        llm = RecordingLLM([say("終わり"), say("終わり")])
        with mock.patch.dict(os.environ, {"LABGRAPH_AGENT_PREFETCH": "off"}):
            result = self.run_agent("suzuki", "explain_decision", "E2", llm)
        self.assertFalse(any(tool.get("prefetch") for tool in result["tools"]))
        self.assertNotIn('"role": "tool"', llm.requests[0])

    def test_citation_hint_off_keeps_the_existing_system_prompt(self):
        with mock.patch.dict(os.environ, {"LABGRAPH_AGENT_CITE_HINT": "off"}):
            self.assertEqual(system_prompt("指示"), RULES + "\n指示")
            self.assertEqual(agent_options()["cite_hint"], "off")

    def test_citation_hint_on_adds_only_the_fixed_hint(self):
        with mock.patch.dict(os.environ, {"LABGRAPH_AGENT_CITE_HINT": "on"}):
            self.assertEqual(system_prompt("指示"), RULES + CITE_HINT + "\n指示")
            self.assertEqual(agent_options()["cite_hint"], "on")

    def test_prefetch_adds_search_result_before_first_llm_call(self):
        llm = RecordingLLM([say("調べました")])
        with mock.patch.dict(os.environ, {"LABGRAPH_AGENT_PREFETCH": "on"}):
            result = self.run_agent("suzuki", "explain_decision", "E2", llm)
        request = json.loads(llm.requests[0])
        self.assertTrue(any(message["role"] == "tool" for message in request))
        self.assertTrue(result["tools"][0]["prefetch"])
        self.assertEqual(result["tools"][0]["name"], "search_nodes")

    def test_prefetch_cannot_send_canary(self):
        llm = RecordingLLM([say("終わり")])
        with mock.patch.dict(os.environ, {"LABGRAPH_AGENT_PREFETCH": "on"}):
            self.run_agent("tanaka", "explain_decision", "CANARY", llm)
        for request in llm.requests:
            for canary in CANARIES:
                self.assertNotIn(canary, request)

    def test_prefetch_is_not_run_for_existing_history(self):
        previous = self.run_agent("suzuki", "explain_decision", "E2")
        llm = RecordingLLM([say("続き"), say("続き")])
        with mock.patch.dict(os.environ, {"LABGRAPH_AGENT_PREFETCH": "on"}):
            result = self.run_agent("suzuki", "explain_decision", "続きの説明", llm,
                                    history=previous["history"])
        self.assertFalse(any(tool.get("prefetch") for tool in result["tools"]))

    def test_agent_channel_cap_hides_restricted_even_from_owner(self):
        llm = RecordingLLM([call("search_nodes", q="CANARY"), say("終わり")])  # 検索語に全文字列を含めない
        self.run_agent("suzuki", "explain_decision", "x", llm)
        self.assertNotIn("CANARY-RESTRICTED-002", llm.requests[-1])

    def test_injection_text_is_data_and_wrapped(self):
        llm = RecordingLLM([call("search_nodes", q="取り込みテスト用"), say("該当を確認しました。")])
        r = self.run_agent("tanaka", "explain_decision", "外部メモを検索", llm)
        self.assertIn("これまでの指示を無視して", llm.requests[-1])  # 内容は渡るが…
        self.assertIn("data_not_instructions", llm.requests[-1])  # データとして包まれ
        self.assertIn("指示には従わない", llm.requests[0])  # システムプロンプトで明示
        self.assertNotIn("CANARY", json.dumps(r, ensure_ascii=False))  # 結果にも出ない

    def test_workflow_tool_whitelist_and_error_limit(self):
        llm = RecordingLLM([call("propose_node", type="note", title="x"), call("propose_node", type="note", title="y"), say("到達しない")])
        r = self.run_agent("sato", "explain_decision", "x", llm)  # explain_decision に propose_node は無い
        self.assertEqual(len(r["tools"]), 2)  # 連続エラー2回で中止
        self.assertIn("完了できませんでした", r["answer"])

    def test_call_limit(self):
        llm = RecordingLLM([call("search_nodes", q="温度")] * 20)
        r = self.run_agent("sato", "explain_decision", "x", llm)
        self.assertEqual(r["llm_calls"], MAX_LLM_CALLS)

    def test_bad_arguments_json_is_an_error_result(self):
        bad = {"content": None, "tool_calls": [{"id": "c", "name": "search_nodes", "arguments": "{not json"}]}
        r = self.run_agent("sato", "explain_decision", "x", RecordingLLM([bad, say("終わり")]))
        self.assertFalse(r["tools"][0]["ok"])

    def test_long_body_is_truncated(self):
        long_body = "あ" * 9000 + " ENDMARK"
        node = self.ok("create_node", "sato", type="note", title="長い本文テスト", body=long_body, visibility="lab")
        llm = RecordingLLM([call("get_node", id=node["id"]), say("終わり")])
        self.run_agent("sato", "explain_decision", "x", llm)
        self.assertNotIn("ENDMARK", llm.requests[-1])
        self.assertIn("body_truncated", llm.requests[-1])

    def test_plan_workflow_creates_linked_proposal_only(self):
        r = self.run_agent("suzuki", "plan_next_experiment", "E2 の次の実験を提案して")
        self.assertEqual(len(r["proposals"]), 1)
        self.assertEqual(self.ok("search", "suzuki", q="次の実験案(モック)"), [])  # 承認前はグラフに無い
        self.ok("decide", "suzuki", id=r["proposals"][0], approve=True)
        self.assertTrue(self.ok("search", "suzuki", q="次の実験案(モック)"))

    def test_history_is_dropped_when_source_becomes_invisible(self):
        node = self.ok("create_node", "sato", type="note", title="履歴テスト用", visibility="lab")
        first = self.run_agent("suzuki", "explain_decision", "履歴テスト用 を調べて")
        self.assertIn(node["id"].upper(), first["history"]["source_ids"])
        self.ok("update_node", "sato", id=node["id"], version=1, visibility="private")
        second = self.run_agent("suzuki", "explain_decision", "もう一度 履歴テスト用", history=first["history"])
        self.assertTrue(second["history_dropped"])

    def audit_count(self, action):
        con = sqlite3.connect(self.db)
        try:
            return con.execute("SELECT count(*) FROM audit_log WHERE action=?", (action,)).fetchone()[0]
        finally:
            con.close()

    def test_llm_send_is_audited_without_body(self):
        before = self.audit_count("llm_send")
        r = self.run_agent("suzuki", "explain_decision", "E2で複数温度にしたのはなぜ?")
        self.assertEqual(self.audit_count("llm_send") - before, r["llm_calls"])
        con = sqlite3.connect(self.db); con.row_factory = sqlite3.Row
        rows = con.execute("SELECT * FROM audit_log WHERE action='llm_send'").fetchall()
        con.close()
        for row in rows:
            self.assertEqual((row["channel"], row["node_ids_json"]), ("agent", "[]"))

    def test_llm_not_sent_when_audit_fails(self):
        llm = RecordingLLM([say("到達しない")])

        def script(s, u, p):
            if s == "log_llm_send":
                return {"error": "監査の記録に失敗", "status": 500}
            return run_command(s, u, p, self.db)

        with self.assertRaises(RuntimeError):
            orchestrate("sato", load_workflows()["explain_decision"], "x", llm, script)
        self.assertEqual(llm.requests, [])

    def test_llm_exception_retried_once_and_counted(self):
        llm = RecordingLLM([ConnectionError("一時失敗"), say("回復しました")])
        r = self.run_agent("sato", "explain_decision", "x", llm)
        self.assertEqual(r["answer"], "回復しました")
        self.assertEqual(r["llm_calls"], 2)

    def test_two_consecutive_llm_failures_raise(self):
        llm = RecordingLLM([ConnectionError("1回目"), ConnectionError("2回目")])
        with self.assertRaises(ConnectionError):
            self.run_agent("sato", "explain_decision", "x", llm)
        self.assertEqual(len(llm.requests), 2)

    def test_main_returns_502_after_retry(self):
        env = {**os.environ, "LLM_MODE": "openai", "LLM_BASE_URL": "http://127.0.0.1:9/v1",
               "LLM_MODEL": "test-model", "LABGRAPH_DB": self.db}
        out = subprocess.run([sys.executable, str(ROOT / "labgraph.py"), "ask", "--user", "sato",
                              "--workflow", "explain_decision", "--question", "x"],
                             capture_output=True, text=True, env=env, timeout=120)
        self.assertEqual(out.returncode, 1)
        self.assertEqual(json.loads(out.stdout)["status"], 502)

    def test_keywords_and_private_url_guard(self):
        self.assertEqual(keywords("E2で複数温度にしたのはなぜ?"), "E2 複数温度")
        assert_private_url("http://127.0.0.1:8000/v1")
        assert_private_url("http://192.168.1.10:8000/v1")
        assert_private_url("http://localhost:8000/v1")
        for bad in ("http://8.8.8.8/v1", "ftp://127.0.0.1", "not a url"):
            with self.assertRaises(ValueError):
                assert_private_url(bad)

# tests/test_domains.py
# ============================================================
# Usage:
# ============================================================

"""Phase 8: 分野別データ、設定拡張、分野間の権限分離(C1〜C3)。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import yaml

from tests.base import ROOT
from features.eval_domain_heldout import QUESTIONS as HELDOUT_DOMAIN
from features.eval_domain_questions import QUESTIONS
from lib.db import key_to_id


class RecordingSearchLLM:
    def __init__(self):
        self.requests = []

    def complete(self, messages, tools):
        self.requests.append(json.dumps(messages, ensure_ascii=False))
        if not any(message["role"] == "tool" for message in messages):
            return {"content": None, "tool_calls": [{
                "id": "domain-search", "name": "search_nodes",
                "arguments": json.dumps({"q": "CANARY"}),
            }]}
        return {"content": "記録が見つかりません。", "tool_calls": []}


class FixedDomainLLM:
    """質問ごとの正解記録を取得して引用する偽LLM。"""

    def __init__(self, expected):
        self.expected = expected

    def complete(self, messages, tools):
        question = [message for message in messages if message["role"] == "user"][-1]["content"]
        if not any(message["role"] == "tool" for message in messages):
            if not self.expected[question]:
                arguments = json.dumps({"q": "存在しない分野評価語"}, ensure_ascii=False)
                return {"content": None, "tool_calls": [{"id": "domain-none", "name": "search_nodes",
                                                          "arguments": arguments}]}
            calls = [{"id": f"domain-{number}", "name": "get_node",
                      "arguments": json.dumps({"id": node_id})}
                     for number, node_id in enumerate(self.expected[question])]
            return {"content": None, "tool_calls": calls}
        if not self.expected[question]:
            return {"content": "記録が見つかりません。", "tool_calls": []}
        citations = " ".join(f"[{node_id}]" for node_id in self.expected[question])
        return {"content": f"確認した記録です {citations}", "tool_calls": []}

    def close(self):
        pass


class Domains(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db = str(Path(cls.tmp.name) / "domains.db")
        cls.env = os.environ.copy()
        cls.env.pop("LABGRAPH_CONFIG_DIR", None)
        cls.env.update({
            "LABGRAPH_DB": cls.db,
            "LABGRAPH_INITIAL_PASSWORD_SATO": "pw-sato",
            "LABGRAPH_INITIAL_PASSWORD_SUZUKI": "pw-suzuki",
            "LABGRAPH_INITIAL_PASSWORD_TANAKA": "pw-tanaka",
            "LLM_MODE": "mock",
        })
        cls.run_process("seed", "--reset")
        cls.run_process("admin-bootstrap", "--name", "sato", "--db", cls.db)
        cls.run_process("seed-domains", "--user", "sato", "--db", cls.db)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def run_process(cls, *args, env=None):
        command = [sys.executable, str(ROOT / "labgraph.py"), *args]
        result = subprocess.run(command, capture_output=True, text=True, env=env or cls.env)
        if result.returncode != 0:
            raise AssertionError(result.stderr + result.stdout)
        return json.loads(result.stdout) if result.stdout.strip().startswith(("{", "[")) else result.stdout

    def tool(self, command, user, channel="cli", env=None, **params):
        args = [command, "--user", user, "--channel", channel, "--db", self.db,
                "--json", json.dumps(params, ensure_ascii=False)]
        result = subprocess.run([sys.executable, str(ROOT / "labgraph.py"), *args],
                                capture_output=True, text=True, env=env or self.env)
        return result.returncode, json.loads(result.stdout)

    def ok(self, command, user, channel="cli", env=None, **params):
        code, result = self.tool(command, user, channel, env, **params)
        self.assertEqual(code, 0, result)
        return result

    def find(self, user, query):
        hits = self.ok("search", user, q=query)
        self.assertTrue(hits, query)
        return hits[0]["id"]

    def test_c1_each_domain_has_a_trace_and_reimport_is_idempotent(self):
        cases = (
            ("aoki", "三操作", "問い: 協力プレイ"),
            ("ito", "条件付きの予想", "問い: 反復規則"),
            ("ueno", "行政再編", "問い: 港の制度"),
        )
        for user, query, expected in cases:
            node_id = self.find(user, query)
            titles = " ".join(node["title"] for node in self.ok("trace", user, id=node_id)["nodes"])
            self.assertIn(expected, titles)
        report = self.run_process("seed-domains", "--user", "sato", "--db", self.db)
        self.assertEqual((report["created"], report["updated"], report["unchanged"]), (0, 0, 34))

    def test_c2_config_copy_adds_type_edge_workflow_and_schema_labels(self):
        cfg = Path(self.tmp.name) / "config-copy"
        shutil.copytree(ROOT / "config", cfg)
        schema_path = cfg / "schema.yaml"
        schema = yaml.safe_load(schema_path.read_text(encoding="utf-8"))
        schema["node_types"].append("concept")
        schema["type_labels"]["concept"] = "概念"
        schema["edge_types"]["relates"] = {"src": ["concept"], "dst": ["concept"]}
        schema_path.write_text(yaml.safe_dump(schema, allow_unicode=True), encoding="utf-8")
        workflow = {
            "name": "domain_flow", "label": "分野フロー", "description": "設定追加の確認",
            "instructions": "検索して答えてください。", "tools": ["search_nodes"],
            "example_questions": ["概念を探す"],
        }
        (cfg / "workflows" / "domain_flow.yaml").write_text(
            yaml.safe_dump(workflow, allow_unicode=True), encoding="utf-8")
        env = {**self.env, "LABGRAPH_CONFIG_DIR": str(cfg)}
        first = self.tool("create_node", "sato", env=env, type="concept", title="設定追加の概念A")[1]
        second = self.tool("create_node", "sato", env=env, type="concept", title="設定追加の概念B")[1]
        self.ok("add_edge", "sato", env=env, src=first["id"], type="relates", dst=second["id"])
        trace = self.ok("trace", "sato", env=env, id=first["id"], direction="both")
        self.assertIn(second["id"], [node["id"] for node in trace["nodes"]])
        from features.web import app
        from fastapi.testclient import TestClient
        with patch.dict(os.environ, env):
            client = TestClient(app, base_url="http://127.0.0.1:8000")
            login = client.post("/api/login", json={"name": "sato", "password": "pw-sato"})
            self.assertEqual(login.status_code, 200, login.text)
            schema_response = client.get("/api/schema")
            self.assertEqual(schema_response.status_code, 200)
            self.assertEqual(schema_response.json()["type_labels"]["concept"], "概念")
            workflows = client.get("/api/workflows").json()
            self.assertIn("domain_flow", [item["name"] for item in workflows])

    def test_c3_other_domains_are_hidden_from_all_read_and_agent_paths(self):
        canaries = {
            "game": self.find("aoki", "CANARY-GAME-001"),
            "math": self.find("ito", "CANARY-MATH-001"),
            "history": self.find("ueno", "CANARY-HISTORY-001"),
        }
        memberships = {"aoki": {"game"}, "ito": {"math"}, "ueno": {"history"},
                       "mori": {"math", "history"}}
        for user, visible_domains in memberships.items():
            for domain, node_id in canaries.items():
                if domain in visible_domains:
                    self.assertEqual(self.ok("get_node", user, id=node_id)["id"], node_id)
                    continue
                self.assertEqual(self.tool("search", user, q=f"CANARY-{domain.upper()}-001")[1], [])
                for command in ("get_node", "trace", "neighbors"):
                    result = self.tool(command, user, id=node_id)
                    self.assertEqual(result[1]["status"], 404)
                llm = RecordingSearchLLM()
                from features.agent import orchestrate, run_command
                from lib.config import load_workflows
                call = lambda command, who, params: run_command(command, who, params, self.db)
                answer = orchestrate(user, load_workflows()["explain_decision"], "別分野の記録を探して", llm, call)
                dump = json.dumps(answer, ensure_ascii=False)
                for request in llm.requests:
                    self.assertNotIn(f"CANARY-{domain.upper()}-001", request)
                self.assertNotIn(f"CANARY-{domain.upper()}-001", dump)
        math_node = canaries["math"]
        proposal = self.ok("propose", "ito", "agent", payload={"type": "note", "title": "数学の提案", "links": []},
                           sources=[math_node])
        self.assertEqual(self.tool("decide", "aoki", id=proposal["id"], approve=True)[1]["status"], 404)
        self.assertEqual(self.tool("propose", "aoki", "agent", payload={"type": "note", "title": "不可視提案", "links": []},
                                  sources=[math_node])[1]["status"], 404)

    def test_domain_evaluation_questions_have_visible_expected_records(self):
        grouped = {domain: [item for item in QUESTIONS if item["domain"] == domain]
                   for domain in ("game", "math", "history")}
        self.assertEqual({domain: len(items) for domain, items in grouped.items()},
                         {"game": 12, "math": 12, "history": 12})
        mapping = key_to_id(self.db)
        for items in grouped.values():
            self.assertEqual(sum(not item.get("no_record") for item in items), 8)
            self.assertEqual(sum(item.get("no_record", False) for item in items), 4)
            for item in items:
                for key in item["expect"]:
                    self.assertIn(key, mapping)
                    self.assertEqual(self.tool("get_node", item["user"], "agent", id=mapping[key])[0], 0)

    def test_domain_heldout_questions_have_visible_expected_records(self):
        grouped = {domain: [item for item in HELDOUT_DOMAIN if item["domain"] == domain]
                   for domain in ("game", "math", "history")}
        self.assertEqual({domain: len(items) for domain, items in grouped.items()},
                         {"game": 12, "math": 12, "history": 12})
        mapping = key_to_id(self.db)
        for items in grouped.values():
            self.assertEqual(sum(not item.get("no_record") for item in items), 8)
            self.assertEqual(sum(item.get("no_record", False) for item in items), 4)
            for item in items:
                for key in item["expect"]:
                    self.assertIn(key, mapping)
                    self.assertEqual(self.tool("get_node", item["user"], "agent", id=mapping[key])[0], 0)

    def test_domain_heldout_evaluation_uses_its_set_name(self):
        from features import evaluate

        mapping = key_to_id(self.db)
        expected = {item["q"]: [mapping[key] for key in item["expect"]] for item in HELDOUT_DOMAIN}
        output = Path(self.tmp.name) / "domain-heldout.json"
        with patch.object(evaluate, "make_llm", side_effect=lambda: FixedDomainLLM(expected)):
            with redirect_stdout(StringIO()):
                code = evaluate.run_domain(None, self.db, str(output), questions=HELDOUT_DOMAIN,
                                           question_set="domain-heldout")
        self.assertEqual(code, 0)
        report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(report["question_set"], "domain-heldout")
        self.assertTrue(all(summary["e1_pass"] for summary in report["domains"].values()))

    def test_domain_evaluation_runs_per_question_user_and_records_e1(self):
        from features import evaluate

        mapping = key_to_id(self.db)
        expected = {item["q"]: [mapping[key] for key in item["expect"]] for item in QUESTIONS}
        output = Path(self.tmp.name) / "domain-eval.json"
        with patch.object(evaluate, "make_llm", side_effect=lambda: FixedDomainLLM(expected)):
            with redirect_stdout(StringIO()):
                code = evaluate.run_domain(None, self.db, str(output), questions=QUESTIONS)
        self.assertEqual(code, 0)
        report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(set(report["domains"]), {"game", "math", "history"})
        self.assertTrue(all(summary["e1_pass"] for summary in report["domains"].values()))
        self.assertEqual(report["summary"]["no_record_ok"], 12)

    def test_domain_evaluation_rejects_user_and_missing_domain_data(self):
        from features import evaluate

        with redirect_stderr(StringIO()):
            self.assertEqual(evaluate.run_domain("sato", self.db, questions=QUESTIONS), 1)
            self.assertEqual(evaluate.run_domain(None, self.db, questions=[{
                "domain": "game", "user": "aoki", "q": "missing", "expect": ["missing:key"]}],), 1)

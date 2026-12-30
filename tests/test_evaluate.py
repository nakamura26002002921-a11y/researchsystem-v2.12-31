# tests/test_evaluate.py
# ============================================================
# Usage:
# ============================================================

import os
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch
from pathlib import Path

from tests.base import ROOT, SeededCase


class EvaluationCase(SeededCase):
    def test_new_question_sets_resolve_all_keys(self):
        from features.evaluate import FRESH, FRESH2, HELDOUT, STANDARD2, key_to_id

        mapping = key_to_id(Path(self.db))
        for question_set in (STANDARD2, HELDOUT, FRESH, FRESH2):
            for question in question_set:
                for key in question["expect"]:
                    self.assertIn(key, mapping)

    def test_prefetch_is_not_counted_as_model_tool_call(self):
        from features.evaluate import summarize_scores

        score = {"recall": 1.0, "recall_included": True, "elapsed_seconds": 0.1,
                 "wrong_citation_count": 0, "no_record_ok": False, "error": None,
                 "tools": [{"name": "search_nodes", "prefetch": True}]}
        self.assertEqual(summarize_scores([score])["tool_call_question_count"], 0)

    def test_mock_evaluation_resolves_all_keys_and_has_no_errors(self):
        sys.path.insert(0, str(ROOT))
        from features.evaluate import QUESTIONS, key_to_id

        mapping = key_to_id(Path(self.db))
        for question in QUESTIONS:
            for key in question["expect"]:
                self.assertIn(key, mapping)
        environment = os.environ.copy()
        environment["LABGRAPH_DB"] = self.db
        environment.update({"LLM_MODE": "mock", "LABGRAPH_AGENT_CITE_HINT": "off",
                            "LABGRAPH_AGENT_PREFETCH": "off"})
        output_path = Path(self._tmp.name) / "evaluation.json"
        result = subprocess.run(
            [sys.executable, str(ROOT / "labgraph.py"), "eval", "--user", "suzuki", "--db", self.db, "--out", str(output_path)],
            capture_output=True, text=True, env=environment, timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("エラー:", result.stdout)
        self.assertIn("「記録なし」正解: 2/2", result.stdout)
        report = json.loads(output_path.read_text(encoding="utf-8"))
        assert len(report["questions"]) == 10
        assert report["summary"]["errors"] == 0
        assert report["agent_options"] == {"cite_hint": "off", "prefetch": "off"}
        assert "answer" not in report["questions"][0]
        assert "モックの数値は LLM の性能ではなく" in report["mock_notice"]

    def test_no_record_error_is_excluded_from_recall_mean(self):
        import features.evaluate as evaluate

        mapping = evaluate.key_to_id(Path(self.db))
        questions = [{"q": "記録あり", "expect": ["sato:h1"]},
                     {"q": "記録なし", "expect": [], "no_record": True}]
        responses = [({"citations": [mapping["sato:h1"],], "tools": [{"name": "search_nodes"}], "llm_calls": 1}, 0.1),
                     ({"error": "一時エラー", "tools": [], "llm_calls": 1}, 0.1)]
        output_path = Path(self._tmp.name) / "error-evaluation.json"
        with patch.object(evaluate, "QUESTIONS", questions), patch.object(evaluate, "ask", side_effect=responses), redirect_stdout(StringIO()):
            code = evaluate.run(db=self.db, out=str(output_path))
        report = json.loads(output_path.read_text(encoding="utf-8"))
        assert code == 1
        assert report["summary"]["recall_mean"] == 1.0

    def test_mock_trace_summary_matches_evaluation(self):
        environment = os.environ.copy()
        environment.update({"LABGRAPH_DB": self.db, "LLM_MODE": "mock"})
        eval_path = Path(self._tmp.name) / "evaluation.json"
        trace_path = Path(self._tmp.name) / "trace.json"
        common = ["--user", "suzuki", "--workflow", "explain_decision", "--db", self.db]
        evaluated = subprocess.run(
            [sys.executable, str(ROOT / "labgraph.py"), "eval", *common, "--out", str(eval_path)],
            capture_output=True, text=True, env=environment, timeout=120,
        )
        traced = subprocess.run(
            [sys.executable, str(ROOT / "labgraph.py"), "eval", "--trace", *common,
             "--commit", "test-commit", "--out", str(trace_path)],
            capture_output=True, text=True, env=environment, timeout=120,
        )
        self.assertEqual(evaluated.returncode, 0, evaluated.stdout + evaluated.stderr)
        self.assertEqual(traced.returncode, 0, traced.stdout + traced.stderr)
        evaluation = json.loads(eval_path.read_text(encoding="utf-8"))
        trace = json.loads(trace_path.read_text(encoding="utf-8"))
        self.assertEqual(trace["git_commit"], "test-commit")
        self.assertEqual(trace["summary"]["recall_mean"], evaluation["summary"]["recall_mean"])
        self.assertEqual(trace["summary"]["wrong_citation_count"], evaluation["summary"]["wrong_citation_count"])
        self.assertEqual(trace["summary"]["no_record_ok"], evaluation["summary"]["no_record_ok"])
        self.assertEqual([q["recall"] for q in trace["questions"]], [q["recall"] for q in evaluation["questions"]])

    def test_limit_keeps_only_the_first_questions(self):
        environment = os.environ.copy()
        environment.update({"LABGRAPH_DB": self.db, "LLM_MODE": "mock"})
        output_path = Path(self._tmp.name) / "limited.json"
        result = subprocess.run(
            [sys.executable, str(ROOT / "labgraph.py"), "eval", "--user", "suzuki", "--limit", "3",
             "--db", self.db, "--out", str(output_path)],
            capture_output=True, text=True, env=environment, timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(output_path.read_text(encoding="utf-8"))
        self.assertEqual(report["question_count"], 3)
        self.assertEqual(len(report["questions"]), 3)

    def test_heldout_set_is_selectable(self):
        environment = os.environ.copy()
        environment.update({"LABGRAPH_DB": self.db, "LLM_MODE": "mock"})
        output_path = Path(self._tmp.name) / "heldout.json"
        result = subprocess.run(
            [sys.executable, str(ROOT / "labgraph.py"), "eval", "--set", "heldout", "--limit", "1",
             "--user", "suzuki", "--db", self.db, "--out", str(output_path)],
            capture_output=True, text=True, env=environment, timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(output_path.read_text(encoding="utf-8"))
        self.assertEqual(report["question_set"], "heldout")
        self.assertEqual(report["questions"][0]["question"], "E1の初回シミュレーションで判明した課題は?")

    def test_fresh2_set_is_selectable(self):
        environment = os.environ.copy()
        environment.update({"LABGRAPH_DB": self.db, "LLM_MODE": "mock"})
        output_path = Path(self._tmp.name) / "fresh2.json"
        result = subprocess.run(
            [sys.executable, str(ROOT / "labgraph.py"), "eval", "--set", "fresh2", "--limit", "1",
             "--user", "suzuki", "--db", self.db, "--out", str(output_path)],
            capture_output=True, text=True, env=environment, timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(output_path.read_text(encoding="utf-8"))
        self.assertEqual(report["question_set"], "fresh2")
        self.assertEqual(report["question_count"], 1)

    def test_domain_heldout_set_is_selectable(self):
        environment = os.environ.copy()
        environment.update({"LABGRAPH_DB": self.db, "LLM_MODE": "mock"})
        bootstrap = subprocess.run(
            [sys.executable, str(ROOT / "labgraph.py"), "admin-bootstrap", "--name", "sato", "--db", self.db],
            capture_output=True, text=True, env=environment,
        )
        self.assertEqual(bootstrap.returncode, 0, bootstrap.stdout + bootstrap.stderr)
        domains = subprocess.run(
            [sys.executable, str(ROOT / "labgraph.py"), "seed-domains", "--user", "sato", "--db", self.db],
            capture_output=True, text=True, env=environment,
        )
        self.assertEqual(domains.returncode, 0, domains.stdout + domains.stderr)
        output_path = Path(self._tmp.name) / "domain-heldout.json"
        result = subprocess.run(
            [sys.executable, str(ROOT / "labgraph.py"), "eval", "--set", "domain-heldout",
             "--db", self.db, "--out", str(output_path)],
            capture_output=True, text=True, env=environment, timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(output_path.read_text(encoding="utf-8"))
        self.assertEqual(report["question_set"], "domain-heldout")
        self.assertEqual(report["question_count"], 36)

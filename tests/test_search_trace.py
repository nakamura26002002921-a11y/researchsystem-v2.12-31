# tests/test_search_trace.py
# ============================================================
# Usage:
# ============================================================

"""検索(2文字語・3文字語・エスケープ)と来歴追跡(A2・direction・循環・上限)。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

from tests.base import ROOT, SeededCase


class SearchTrace(SeededCase):
    def test_two_char_japanese_uses_like(self):
        self.assertTrue(any("温度" in n["title"] or "温度" in n["body"] for n in self.ok("search", "sato", q="温度")))

    def test_three_char_japanese_uses_fts(self):
        self.assertTrue(self.ok("search", "sato", q="熱安定"))

    def test_fts_syntax_chars_are_harmless(self):
        for q in ('"', "AND OR", "a*b", "(((", "E2 NOT"):
            code, _ = self.tool("search", "sato", q=q)
            self.assertEqual(code, 0, q)

    def test_empty_query_and_limit(self):
        self.assertEqual(self.ok("search", "sato", q="   "), [])
        self.assertLessEqual(len(self.ok("search", "sato", q="の", limit=100)), 20)

    def test_search_and_trace_ties_use_insertion_order(self):
        first = self.ok("create_node", "sato", type="note", title="tieorder")
        second = self.ok("create_node", "sato", type="note", title="tieorder")
        hits = self.ok("search", "sato", q="tieorder")
        self.assertEqual([hits[0]["id"], hits[1]["id"]], [first["id"], second["id"]])
        root = self.ok("create_node", "sato", type="decision", title="trace tie root")
        left = self.ok("create_node", "sato", type="result", title="trace tie first")
        right = self.ok("create_node", "sato", type="result", title="trace tie second")
        self.ok("add_edge", "sato", src=root["id"], type="based_on", dst=left["id"])
        self.ok("add_edge", "sato", src=root["id"], type="based_on", dst=right["id"])
        entries = self.ok("trace", "sato", id=root["id"])["nodes"]
        self.assertEqual([entries[1]["id"], entries[2]["id"]], [left["id"], right["id"]])

    def test_a2_why_trace_of_e2(self):
        e2 = self.find("suzuki", "E2 実験")
        titles = " ".join(n["title"] for n in self.ok("trace", "suzuki", id=e2, direction="why")["nodes"])
        for word in ("DEC", "議論", "R1", "E1", "H1"):
            self.assertIn(word, titles)

    def test_trace_direction_field(self):
        h1 = self.find("sato", "H1 仮説")
        for direction, expected in (("why", {"out"}), ("impact", {"in"})):
            entries = self.ok("trace", "sato", id=h1, direction=direction)["nodes"]
            self.assertIsNone(entries[0]["direction"])
            self.assertTrue({e["direction"] for e in entries[1:]} <= expected)
        both = {e["direction"] for e in self.ok("trace", "sato", id=h1, direction="both")["nodes"][1:]}
        self.assertIn("in", both)

    def test_trace_depth_zero_and_bad_direction(self):
        h1 = self.find("sato", "H1 仮説")
        self.assertEqual(len(self.ok("trace", "sato", id=h1, depth=0)["nodes"]), 1)
        self.assertEqual(self.tool("trace", "sato", id=h1, direction="sideways")[0], 1)

    def test_trace_does_not_cross_invisible_nodes(self):
        """sato の private ノードを経由する経路は、他人には見えない先へ進まない。"""
        a = self.ok("create_node", "sato", type="hypothesis", title="経由テストA")
        b = self.ok("create_node", "sato", type="hypothesis", title="経由テストB(private)")
        c = self.ok("create_node", "sato", type="hypothesis", title="経由テストC", visibility="lab")
        self.ok("add_edge", "sato", src=a["id"], type="revises", dst=b["id"])
        self.ok("add_edge", "sato", src=b["id"], type="revises", dst=c["id"])
        a2 = self.ok("update_node", "sato", id=a["id"], version=1, visibility="lab")
        ids = [n["id"] for n in self.ok("trace", "suzuki", id=a["id"], direction="why")["nodes"]]
        self.assertEqual(ids, [a["id"]])  # b が見えないので c にも届かない

    def test_cycle_terminates(self):
        x = self.ok("create_node", "sato", type="hypothesis", title="循環X")
        y = self.ok("create_node", "sato", type="hypothesis", title="循環Y")
        self.ok("add_edge", "sato", src=x["id"], type="revises", dst=y["id"])
        self.ok("add_edge", "sato", src=y["id"], type="revises", dst=x["id"])
        self.assertEqual(len(self.ok("trace", "sato", id=x["id"], direction="both", depth=10)["nodes"]), 2)

    def test_edge_rules(self):
        r = self.ok("create_node", "sato", type="result", title="規則R")
        e = self.ok("create_node", "sato", type="experiment", title="規則E")
        self.assertEqual(self.tool("add_edge", "sato", src=r["id"], type="tests", dst=e["id"])[0], 1)  # 組み合わせ違反
        first = self.ok("add_edge", "sato", src=r["id"], type="output_of", dst=e["id"])
        second = self.ok("add_edge", "sato", src=r["id"], type="output_of", dst=e["id"])
        self.assertEqual(first["id"], second["id"])  # 冪等
        self.assertEqual(self.tool("add_edge", "suzuki", src=r["id"], type="output_of", dst=e["id"])[0], 1)

    def test_a5_schema_and_workflow_extension_need_no_code_change(self):
        """config/ の一時コピーに型を1つ・ワークフローYAMLを1つ追加し、データ操作コマンドと ask 経由で使える。"""
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "config"
            shutil.copytree(ROOT / "config", cfg)
            schema = yaml.safe_load((cfg / "schema.yaml").read_text(encoding="utf-8"))
            schema["node_types"].append("protocol")
            (cfg / "schema.yaml").write_text(yaml.safe_dump(schema, allow_unicode=True), encoding="utf-8")
            workflow = {"name": "custom_flow", "label": "追加ワークフロー", "description": "テスト用に追加",
                        "instructions": "検索して答えてください。", "tools": ["search_nodes"],
                        "example_questions": ["温度"]}
            (cfg / "workflows" / "custom_flow.yaml").write_text(
                yaml.safe_dump(workflow, allow_unicode=True), encoding="utf-8")
            env = {**os.environ, "LABGRAPH_CONFIG_DIR": str(cfg), "LABGRAPH_DB": self.db}

            def tool(script, **params):
                cmd = [sys.executable, str(ROOT / "labgraph.py"), script, "--user", "sato",
                       "--db", self.db, "--json", json.dumps(params, ensure_ascii=False)]
                out = subprocess.run(cmd, capture_output=True, text=True, env=env)
                self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
                return json.loads(out.stdout)

            node = tool("create_node", type="protocol", title="新型の作業手順")
            self.assertEqual(node["type"], "protocol")
            self.assertTrue(any(h["id"] == node["id"] for h in tool("search", q="新型の作業手順")))
            out = subprocess.run([sys.executable, str(ROOT / "labgraph.py"), "ask", "--user", "sato",
                                  "--workflow", "custom_flow", "--question", "温度について教えて"],
                                 capture_output=True, text=True, env=env, timeout=120)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertTrue(json.loads(out.stdout)["answer"])

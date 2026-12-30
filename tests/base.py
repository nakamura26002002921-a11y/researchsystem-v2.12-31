# tests/base.py
# ============================================================
# Usage:
# ============================================================

"""テスト共通: 一時DBにシードを投入し、labgraph.py を実際のサブプロセスとして呼ぶ。"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PASSWORDS = {"LABGRAPH_INITIAL_PASSWORD_SATO": "pw-sato", "LABGRAPH_INITIAL_PASSWORD_SUZUKI": "pw-suzuki",
             "LABGRAPH_INITIAL_PASSWORD_TANAKA": "pw-tanaka"}


class SeededCase(unittest.TestCase):
    """クラスごとに1回だけシード済みDBを作る(tests/ の各クラスはこれを継承する)。"""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.db = str(Path(cls._tmp.name) / "t.db")
        os.environ["LABGRAPH_DB"] = cls.db
        os.environ.update(PASSWORDS)
        os.environ.pop("LABGRAPH_AGENT_MAX_SENSITIVITY", None)
        out = subprocess.run([sys.executable, str(ROOT / "labgraph.py"), "seed", "--reset"], capture_output=True, text=True)
        assert out.returncode == 0, out.stderr
        cls.seed_report = json.loads(out.stdout)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def tool(self, script, user, channel="cli", **params):
        """labgraph.py <script> を実行して (終了コード, JSON) を返す。"""
        cmd = [sys.executable, str(ROOT / "labgraph.py"), script, "--user", user, "--channel", channel,
               "--db", self.db, "--json", json.dumps(params, ensure_ascii=False)]
        out = subprocess.run(cmd, capture_output=True, text=True)
        return out.returncode, json.loads(out.stdout)

    def ok(self, script, user, channel="cli", **params):
        code, data = self.tool(script, user, channel, **params)
        self.assertEqual(code, 0, data)
        return data

    def find(self, user, key_words, channel="cli", title_starts=None):
        """検索語から ID を引く(IDはランダムなので固定しない)。title_starts があればタイトルの先頭で絞る。"""
        hits = self.ok("search", user, channel, q=key_words)
        if title_starts:
            hits = [h for h in hits if h["title"].startswith(title_starts)]
        self.assertTrue(hits, f"{key_words} が見つからない")
        return hits[0]["id"]

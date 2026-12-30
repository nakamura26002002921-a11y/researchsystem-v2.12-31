# tests/test_permissions.py
# ============================================================
# Usage:
# ============================================================

"""権限: 漏洩テスト(CANARY)、見えない=存在しない、チャネル上限、編集権限。"""
import json

from tests.base import SeededCase

CANARIES = ("CANARY-PRIVATE-001", "CANARY-RESTRICTED-002")


class Permissions(SeededCase):
    def test_a1_seed_counts(self):
        self.assertEqual((self.seed_report["created"], self.seed_report["links"]), (30, 42))

    def test_canary_never_reaches_tanaka(self):
        """tanaka が使えるすべての読み取り経路に CANARY が出ない。"""
        seen = ""
        for channel in ("web", "cli", "agent", "mcp"):
            for word in ("CANARY", *CANARIES, "私的ノート", "力場"):
                seen += json.dumps(self.ok("search", "tanaka", channel, q=word), ensure_ascii=False)
        for node in self.ok("search", "sato", q="ノート メモ 実験 結果 決定 議論"):
            code, data = self.tool("get_node", "tanaka", id=node["id"])
            seen += json.dumps(data, ensure_ascii=False)
            for direction in ("why", "impact", "both"):
                code, data = self.tool("trace", "tanaka", id=node["id"], direction=direction, depth=10)
                seen += json.dumps(data, ensure_ascii=False)
            seen += json.dumps(self.tool("neighbors", "tanaka", id=node["id"])[1], ensure_ascii=False)
        for c in CANARIES:
            self.assertNotIn(c, seen)

    def test_invisible_equals_missing(self):
        secret = self.find("sato", "CANARY-PRIVATE-001")
        code1, invisible = self.tool("get_node", "tanaka", id=secret)
        code2, missing = self.tool("get_node", "tanaka", id="N-ZZZZZZ")
        self.assertEqual((code1, invisible), (code2, missing))
        self.assertEqual(invisible["status"], 404)

    def test_admin_flag_gives_no_access(self):
        # is_admin は列だけ。シードに admin は無いが、sato の private を suzuki は読めない
        secret = self.find("sato", "CANARY-PRIVATE-001")
        self.assertEqual(self.tool("get_node", "suzuki", id=secret)[0], 1)

    def test_restricted_blocked_on_agent_and_mcp(self):
        node = self.find("suzuki", "CANARY-RESTRICTED-002")  # suzuki の restricted(web/cli では見える)
        for channel in ("agent", "mcp"):
            self.assertEqual(self.tool("get_node", "suzuki", channel, id=node)[1]["status"], 404)
        self.assertEqual(self.tool("get_node", "suzuki", "web", id=node)[0], 0)

    def test_only_owner_edits_and_version_conflict(self):
        e2 = self.find("suzuki", "E2 実験")
        self.assertEqual(self.tool("update_node", "sato", id=e2, version=1, title="x")[1]["status"], 403)
        self.ok("update_node", "suzuki", id=e2, version=1, title="E2 実験: 複数温度(300/330/360 K)・反復3本")
        self.assertEqual(self.tool("update_node", "suzuki", id=e2, version=1, title="y")[1]["status"], 409)

    def test_import_key_cannot_be_changed(self):
        e2 = self.find("suzuki", "E2 実験")
        node = self.ok("get_node", "suzuki", id=e2)
        code, data = self.tool("update_node", "suzuki", id=e2, version=node["version"], attrs={"import_key": "hack"})
        self.assertEqual(code, 1)
        code, data = self.tool("create_node", "suzuki", type="note", title="x", attrs={"import_key": "e2"})
        self.assertEqual(code, 1)

    def test_unknown_user_and_channel(self):
        self.assertEqual(self.tool("search", "nobody", q="E2")[1]["status"], 401)
        self.assertEqual(self.tool("search", "sato", "bogus", q="E2")[0], 1)

    def test_audit_has_no_body(self):
        import sqlite3
        self.ok("search", "sato", q="E2")
        rows = sqlite3.connect(self.db).execute("SELECT action, node_ids_json FROM audit_log").fetchall()
        self.assertTrue(rows)
        dump = json.dumps(rows, ensure_ascii=False)
        self.assertNotIn("サンプリング不足", dump)

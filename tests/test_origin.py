# tests/test_origin.py
# ============================================================
# Usage:
# ============================================================

"""版1の改訂理由から導出する記録のoriginを検査する。"""
import sqlite3

from tests.base import SeededCase


class OriginCase(SeededCase):
    def test_human_and_ai_origin_are_in_get_search_and_trace(self):
        human = self.ok("create_node", "sato", type="decision", title="人作成origin", visibility="lab",
                        reason="proposal fake")
        source = self.ok("create_node", "sato", type="note", title="提案の根拠origin", visibility="lab")
        proposal = self.ok("propose", "sato", "agent", payload={
            "type": "decision", "title": "AI作成origin", "body": "提案本文",
            "links": [{"type": "based_on", "to": source["id"]}],
        }, sources=[source["id"]])
        approved = self.ok("decide", "sato", id=proposal["id"], approve=True)
        ai_id = approved["payload"]["approved_node_id"]
        self.assertEqual(self.ok("get_node", "sato", id=human["id"])["origin"], "human")
        ai = self.ok("get_node", "sato", id=ai_id)
        self.assertEqual(ai["origin"], "ai")
        hits = self.ok("search", "sato", q="AI作成origin")
        self.assertEqual(next(item for item in hits if item["id"] == ai_id)["origin"], "ai")
        traced = self.ok("trace", "sato", id=ai_id)["nodes"]
        self.assertEqual({item["origin"] for item in traced}, {"ai", "human"})
        edited = self.ok("update_node", "sato", id=ai_id, version=1, title="AI作成origin編集",
                         reason="人が編集")
        self.assertEqual(edited["origin"], "ai")

    def test_origin_is_derived_and_not_saved_in_snapshot_or_attrs(self):
        node = self.ok("create_node", "sato", type="note", title="origin保存確認", attrs={"memo": "x"})
        con = sqlite3.connect(self.db)
        try:
            snapshot = con.execute("SELECT snapshot_json FROM node_revisions WHERE node_id=?", (node["id"],)).fetchone()[0]
        finally:
            con.close()
        self.assertNotIn('"origin"', snapshot)
        self.assertNotIn("origin", node["attrs"])

    def test_proposal_cannot_supply_reason(self):
        source = self.ok("create_node", "sato", type="decision", title="reason拒否根拠", visibility="lab")
        code, data = self.tool("propose", "sato", "agent", payload={
            "type": "note", "title": "reason指定", "reason": "proposal fake",
        }, sources=[source["id"]])
        self.assertEqual((code, data["status"]), (1, 400))

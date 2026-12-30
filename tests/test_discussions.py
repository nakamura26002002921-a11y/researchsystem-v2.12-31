# tests/test_discussions.py
# ============================================================
# Usage:
# ============================================================

"""記録に付く議論の公開範囲、不可視対象、一覧を検査する。"""
from tests.base import SeededCase


class DiscussionCase(SeededCase):
    def test_discussion_inherits_target_scope_and_lists(self):
        target = self.ok("create_node", "sato", type="decision", title="議論対象lab", visibility="lab")
        result = self.ok("discuss", "suzuki", target=target["id"], title="コメント", body="検討します")
        discussion = result["node"]
        self.assertEqual((discussion["visibility"], discussion["sensitivity"]), ("lab", "internal"))
        self.assertEqual(result["edge"]["type"], "discusses")
        listed = self.ok("discussions", "tanaka", target=target["id"])
        self.assertEqual([item["id"] for item in listed], [discussion["id"]])
        self.assertEqual(listed[0]["body"], "検討します")

    def test_invisible_target_and_discussion_have_same_not_found_error(self):
        target = self.ok("create_node", "sato", type="note", title="議論private", visibility="private")
        hidden = self.tool("discuss", "suzuki", target=target["id"], title="見えない", body="x")[1]
        missing = self.tool("discuss", "suzuki", target="N-NOTFOUND", title="見えない", body="x")[1]
        self.assertEqual(hidden, missing)
        hidden_list = self.tool("discussions", "suzuki", target=target["id"])[1]
        missing_list = self.tool("discussions", "suzuki", target="N-NOTFOUND")[1]
        self.assertEqual(hidden_list, missing_list)

    def test_requested_scope_may_only_be_narrower(self):
        target = self.ok("create_node", "sato", type="note", title="公開範囲の対象", visibility="lab")
        narrow = self.ok("discuss", "suzuki", target=target["id"], title="狭い議論", body="x",
                         visibility="private", sensitivity="restricted")["node"]
        self.assertEqual((narrow["visibility"], narrow["sensitivity"]), ("private", "restricted"))
        broader = self.tool("discuss", "suzuki", target=target["id"], title="広い議論", body="x",
                            sensitivity="public")
        self.assertEqual(broader[1]["status"], 400)

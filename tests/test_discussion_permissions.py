# tests/test_discussion_permissions.py
# ============================================================
# Usage:
# ============================================================

"""議論の機密度は、対象より緩くできない(厳しくする方向だけ)。"""
from features.commands import execute
from tests.base import SeededCase


class DiscussionSensitivity(SeededCase):
    def run_web(self, command, user, params, channel="web"):
        return execute(command, user, params, channel=channel, db=self.db)

    def target(self, sensitivity):
        return self.run_web("create_node", "sato",
                            {"type": "note", "title": "対象", "visibility": "lab", "sensitivity": sensitivity})

    def test_cannot_lower_sensitivity(self):
        node = self.target("restricted")
        for value in ("public", "internal"):
            made = self.run_web("discuss", "suzuki", {"target": node["id"], "title": "t", "sensitivity": value})
            self.assertIn("error", made)

    def test_can_raise_sensitivity(self):
        node = self.target("internal")
        made = self.run_web("discuss", "suzuki", {"target": node["id"], "title": "t", "sensitivity": "restricted"})
        self.assertEqual(made["node"]["sensitivity"], "restricted")
        hidden = self.run_web("get_node", "suzuki", {"id": made["node"]["id"]}, "agent")
        self.assertIn("error", hidden)

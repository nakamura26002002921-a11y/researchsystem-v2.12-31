# tests/test_tasks.py
# ============================================================
# Usage:
# ============================================================

"""共同タスクの作成、状態変更、一覧、提案経路の検査。"""
from tests.base import SeededCase


class TaskCase(SeededCase):
    def project(self):
        return self.ok("projects", "sato")[0]["id"]

    def create_task(self, title="タスク", **attrs):
        values = {"assignee": "suzuki", "state": "todo", "due": None}
        values.update(attrs.pop("attrs", {}))
        return self.ok("create_node", "sato", type="task", title=title,
                       project_id=self.project(), visibility="project", attrs=values, **attrs)

    def test_task_schema_validation_and_visibility(self):
        task = self.create_task(due="2026-12-31")
        self.assertEqual(task["type"], "task")
        self.assertEqual(task["attrs"]["assignee"], "suzuki")
        self.assertEqual(self.ok("get_node", "suzuki", id=task["id"])["id"], task["id"])
        for attrs in ({"assignee": "suzuki", "state": "later"},
                      {"assignee": "suzuki", "state": "todo", "due": "2026-02-30"},
                      {"assignee": "nobody", "state": "todo"},
                      {"assignee": "suzuki", "state": "todo", "extra": True}):
            code, data = self.tool("create_node", "sato", type="task", title="不正タスク",
                                   project_id=self.project(), visibility="project", attrs=attrs)
            self.assertEqual((code, data["status"]), (1, 400 if "nobody" not in str(attrs) else 404))

    def test_owner_and_assignee_change_state_with_conflict_protection(self):
        task = self.create_task(title="状態変更対象")
        changed = self.ok("set_task_state", "suzuki", id=task["id"], version=1, state="doing")
        self.assertEqual((changed["attrs"]["state"], changed["version"]), ("doing", 2))
        self.assertEqual(self.tool("set_task_state", "sato", id=task["id"], version=1, state="done")[1]["status"], 409)
        self.assertEqual(self.tool("set_task_state", "tanaka", id=task["id"], version=2, state="done")[1]["status"], 403)
        self.assertEqual(self.tool("set_task_state", "suzuki", "agent", id=task["id"], version=2, state="done")[1]["status"], 403)
        current = self.ok("get_node", "sato", id=task["id"])
        self.assertEqual((current["title"], current["body"], current["attrs"]["state"]), ("状態変更対象", "", "doing"))

    def test_task_list_filters_and_due_order(self):
        late = self.create_task(title="期限後", attrs={"assignee": "suzuki", "state": "todo", "due": "2027-01-03"})
        soon = self.create_task(title="期限前", attrs={"assignee": "suzuki", "state": "doing", "due": "2026-12-30"})
        no_due = self.create_task(title="期限なし", attrs={"assignee": "suzuki", "state": "done", "due": None})
        listed = self.ok("tasks", "suzuki")
        selected = [x["id"] for x in listed if x["id"] in {late["id"], soon["id"], no_due["id"]}]
        self.assertEqual(selected, [soon["id"], late["id"], no_due["id"]])
        doing = [x["id"] for x in self.ok("tasks", "suzuki", state="doing")]
        self.assertEqual([item for item in doing if item in {late["id"], soon["id"], no_due["id"]}], [soon["id"]])

    def test_task_proposal_is_validated_before_and_at_approval(self):
        source = self.ok("create_node", "suzuki", type="decision", title="タスク提案の根拠", visibility="lab")
        bad = self.tool("propose", "suzuki", "agent", payload={
            "type": "task", "title": "不正提案", "attrs": {"assignee": "nobody", "state": "todo"},
        }, sources=[source["id"]])
        self.assertEqual((bad[0], bad[1]["status"]), (1, 404))
        good = self.ok("propose", "suzuki", "agent", payload={
            "type": "task", "title": "正しい提案", "attrs": {"assignee": "sato", "state": "todo"},
        }, sources=[source["id"]])
        approved = self.ok("decide", "suzuki", id=good["id"], approve=True)
        node = self.ok("get_node", "suzuki", id=approved["payload"]["approved_node_id"])
        self.assertEqual(node["attrs"]["assignee"], "sato")

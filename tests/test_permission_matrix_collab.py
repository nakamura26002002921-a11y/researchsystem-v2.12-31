# tests/test_permission_matrix_collab.py
# ============================================================
# Usage:
# ============================================================

"""Phase 9で増えた記録・タスク・議論の権限を経路横断で確認する。"""
import json

from features.commands import execute
from tests.base import SeededCase


class CollaborationPermissionMatrix(SeededCase):
    channels = ("web", "cli", "agent", "mcp")
    viewers = ("sato", "suzuki", "tanaka")

    def call(self, command, user, params=None, channel="web"):
        return execute(command, user, params or {}, channel=channel, db=self.db)

    def project_ids(self):
        return {item["name"]: item["id"] for item in self.call("projects", "sato", channel="cli")}

    def make_matrix(self):
        projects = self.project_ids()
        cases = []
        for visibility in ("private", "project", "lab"):
            for sensitivity in ("public", "internal", "restricted"):
                for project_name in ("熱安定性研究", "力場検証"):
                    marker = f"permission-matrix-{visibility}-{sensitivity}-{project_name}"
                    node = self.call("create_node", "sato", {
                        "type": "note", "title": marker, "body": marker,
                        "project_id": projects[project_name], "visibility": visibility,
                        "sensitivity": sensitivity,
                    }, "web")
                    self.assertNotIn("error", node)
                    cases.append((visibility, sensitivity, project_name, marker, node["id"]))
        return projects, cases

    def visible(self, visibility, sensitivity, project_name, viewer, channel):
        members = {
            "熱安定性研究": {"sato", "suzuki", "tanaka"},
            "力場検証": {"sato", "suzuki"},
        }
        scope = viewer == "sato" if visibility == "private" else (
            viewer in members[project_name] if visibility == "project" else True)
        cap = channel in ("web", "cli") or sensitivity != "restricted"
        return scope and cap

    def test_get_search_trace_neighbors_matrix_hides_all_fields(self):
        _, cases = self.make_matrix()
        for visibility, sensitivity, project, marker, node_id in cases:
            for viewer in self.viewers:
                for channel in self.channels:
                    want = self.visible(visibility, sensitivity, project, viewer, channel)
                    with self.subTest(visibility=visibility, sensitivity=sensitivity, project=project,
                                      viewer=viewer, channel=channel):
                        got = self.call("get_node", viewer, {"id": node_id}, channel)
                        found = self.call("search", viewer, {"q": marker}, channel)
                        trace = self.call("trace", viewer, {"id": node_id}, channel)
                        neighbors = self.call("neighbors", viewer, {"id": node_id}, channel)
                        if want:
                            self.assertEqual(got["id"], node_id)
                            self.assertEqual(got["origin"], "human")
                            self.assertIn(node_id, [item["id"] for item in found])
                            self.assertEqual(trace["nodes"][0]["id"], node_id)
                            self.assertEqual(trace["nodes"][0]["origin"], "human")
                            self.assertEqual(neighbors["node"]["id"], node_id)
                        else:
                            for result in (got, trace, neighbors):
                                self.assertEqual(result["status"], 404)
                                self.assertNotIn(marker, json.dumps(result, ensure_ascii=False))
                                self.assertNotIn(node_id, json.dumps(result, ensure_ascii=False))
                            self.assertEqual(found, [])

    def test_tasks_write_paths_and_visibility(self):
        projects = self.project_ids()
        task = self.call("create_node", "sato", {
            "type": "task", "title": "matrix-task", "body": "task body",
            "project_id": projects["熱安定性研究"], "visibility": "project",
            "sensitivity": "internal", "attrs": {"assignee": "suzuki", "state": "todo", "due": None},
        }, "web")
        self.assertNotIn("error", task)
        task_id = task["id"]
        self.assertIn(task_id, [item["id"] for item in self.call("tasks", "sato", channel="cli")])
        self.assertIn(task_id, [item["id"] for item in self.call("tasks", "suzuki", channel="web")])
        self.assertNotIn(task_id, [item["id"] for item in self.call("tasks", "tanaka", channel="web")])
        for channel in ("agent", "mcp"):
            denied = self.call("set_task_state", "sato", {"id": task_id, "version": 1, "state": "doing"}, channel)
            self.assertEqual(denied["status"], 403)
        changed = self.call("set_task_state", "suzuki", {"id": task_id, "version": 1, "state": "doing"}, "cli")
        self.assertEqual(changed["attrs"]["state"], "doing")
        body_edit = self.call("update_node", "suzuki", {"id": task_id, "version": 2, "body": "改変"}, "web")
        self.assertEqual(body_edit["status"], 403)
        outsider = self.call("set_task_state", "tanaka", {"id": task_id, "version": 2, "state": "done"}, "web")
        self.assertEqual(outsider["status"], 403)
        private_assignee = self.call("create_node", "sato", {
            "type": "task", "title": "private-task", "visibility": "private",
            "attrs": {"assignee": "suzuki", "state": "todo", "due": None},
        }, "web")
        self.assertEqual(private_assignee["status"], 404)

    def test_discussion_proposal_and_decision_paths_inherit_scope(self):
        projects = self.project_ids()
        target = self.call("create_node", "sato", {
            "type": "note", "title": "discussion-target", "body": "target body",
            "project_id": projects["熱安定性研究"], "visibility": "project", "sensitivity": "internal",
        }, "cli")
        discussion = self.call("discuss", "suzuki", {"target": target["id"], "title": "discussion", "body": "body"}, "web")
        self.assertEqual((discussion["node"]["visibility"], discussion["node"]["sensitivity"],
                          discussion["node"]["project_id"]), ("project", "internal", projects["熱安定性研究"]))
        self.assertIn(discussion["node"]["id"], [item["id"] for item in self.call(
            "discussions", "tanaka", {"target": target["id"]}, "mcp")])
        lower = self.call("discuss", "suzuki", {
            "target": target["id"], "title": "too loose", "sensitivity": "public",
        }, "web")
        self.assertEqual(lower["status"], 400)
        invisible = self.call("create_node", "sato", {
            "type": "note", "title": "private-target", "visibility": "private", "sensitivity": "internal",
        }, "web")
        hidden_discuss = self.call("discuss", "suzuki", {
            "target": invisible["id"], "title": "hidden", "body": "hidden body",
        }, "web")
        missing_discuss = self.call("discuss", "suzuki", {
            "target": "N-NOT-FOUND", "title": "hidden", "body": "hidden body",
        }, "web")
        self.assertEqual(hidden_discuss, missing_discuss)
        source = self.call("create_node", "sato", {
            "type": "note", "title": "proposal-source", "project_id": projects["熱安定性研究"],
            "visibility": "project", "sensitivity": "internal",
        }, "web")
        proposal = self.call("propose", "suzuki", {
            "payload": {"type": "decision", "title": "proposed decision",
                        "links": [{"type": "based_on", "to": source["id"]}]},
            "sources": [source["id"]],
        }, "agent")
        self.assertNotIn("error", proposal)
        self.assertEqual(self.call("decide", "sato", {"id": proposal["id"], "approve": True}, "web")["status"], 404)
        approved = self.call("decide", "suzuki", {"id": proposal["id"], "approve": True}, "web")
        node = self.call("get_node", "suzuki", {"id": approved["payload"]["approved_node_id"]}, "web")
        self.assertEqual((node["visibility"], node["sensitivity"], node["project_id"], node["origin"]),
                         ("project", "internal", projects["熱安定性研究"], "ai"))
        supplied = self.call("propose", "suzuki", {
            "payload": {"type": "note", "title": "scope override", "visibility": "lab"},
            "sources": [source["id"]],
        }, "agent")
        self.assertEqual(supplied["status"], 400)

    def test_narrowing_parent_hides_discussion_and_task_safely(self):
        projects = self.project_ids()
        target = self.call("create_node", "sato", {
            "type": "note", "title": "narrowed-target", "visibility": "lab", "sensitivity": "internal",
        }, "web")
        discussion = self.call("discuss", "suzuki", {"target": target["id"], "title": "attached", "body": "body"}, "web")
        narrowed = self.call("update_node", "sato", {
            "id": target["id"], "version": 1, "visibility": "private",
        }, "web")
        self.assertEqual(narrowed["visibility"], "private")
        self.assertEqual(self.call("discussions", "suzuki", {"target": target["id"]}, "web")["status"], 404)
        discussion_after = self.call("get_node", "suzuki", {"id": discussion["node"]["id"]}, "web")
        self.assertEqual(discussion_after["id"], discussion["node"]["id"])
        task = self.call("create_node", "sato", {
            "type": "task", "title": "narrowed-task", "project_id": projects["熱安定性研究"],
            "visibility": "project", "sensitivity": "internal",
            "attrs": {"assignee": "suzuki", "state": "todo", "due": None},
        }, "web")
        denied_narrow = self.call("update_node", "sato", {
            "id": task["id"], "version": 1, "visibility": "private",
        }, "web")
        self.assertEqual(denied_narrow["status"], 404)
        self.assertIn(task["id"], [item["id"] for item in self.call("tasks", "suzuki", channel="web")])

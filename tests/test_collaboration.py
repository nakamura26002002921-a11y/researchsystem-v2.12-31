# tests/test_collaboration.py
# ============================================================
# Usage:
# ============================================================

"""Phase 9のD1〜D4・F1受け入れ確認。"""
import json
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

from tests.base import ROOT, SeededCase


class CollaborationCase(SeededCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        result = subprocess.run(
            [sys.executable, str(ROOT / "labgraph.py"), "admin-bootstrap", "--name", "sato", "--db", cls.db],
            input="", capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stderr + result.stdout

    def project_id(self):
        return self.ok("projects", "sato")[0]["id"]

    def test_d1_d2_task_owner_assignee_and_canary_filter(self):
        task = self.ok("create_node", "sato", type="task", title="CANARY-TASK-001", project_id=self.project_id(),
                       visibility="project", attrs={"assignee": "suzuki", "due": "2026-12-31", "state": "todo"})
        changed = self.ok("set_task_state", "suzuki", id=task["id"], version=1, state="done")
        self.assertEqual(changed["attrs"]["state"], "done")
        body_edit = self.tool("update_node", "suzuki", id=task["id"], version=2, body="変更")
        self.assertEqual(body_edit[1]["status"], 403)
        self.assertNotIn("CANARY", json.dumps(self.ok("tasks", "tanaka"), ensure_ascii=False))

    def test_d3_invisible_discussion_list_does_not_leak_canary(self):
        target = self.ok("create_node", "sato", type="note", title="CANARY-DISCUSSION-001", visibility="private")
        self.ok("discuss", "sato", target=target["id"], title="CANARY-DISCUSSION-BODY", body="秘密")
        result = self.tool("discussions", "tanaka", target=target["id"])
        self.assertEqual(result[1]["status"], 404)
        self.assertNotIn("CANARY", json.dumps(result, ensure_ascii=False))

    def test_d4_origin_is_immutable_and_hidden_canary_has_no_origin(self):
        source = self.ok("create_node", "sato", type="note", title="CANARY-ORIGIN-001", visibility="private")
        human = self.ok("get_node", "sato", id=source["id"])
        proposal = self.ok("propose", "sato", "agent", payload={"type": "note", "title": "AI origin acceptance"},
                          sources=[source["id"]])
        approved = self.ok("decide", "sato", id=proposal["id"], approve=True)
        ai_id = approved["payload"]["approved_node_id"]
        self.assertEqual(human["origin"], "human")
        self.assertEqual(self.ok("get_node", "sato", id=ai_id)["origin"], "ai")
        self.assertEqual(self.ok("search", "tanaka", q="CANARY-ORIGIN-001"), [])
        hidden = self.tool("get_node", "tanaka", id=source["id"])
        self.assertEqual(hidden[1]["status"], 404)
        self.assertNotIn("origin", json.dumps(hidden, ensure_ascii=False))

    def test_f1_backup_and_restore_to_a_new_database(self):
        with tempfile.TemporaryDirectory() as directory:
            backup = Path(directory) / "backup.db"
            restored = Path(directory) / "restored.db"
            command = [sys.executable, str(ROOT / "labgraph.py")]
            made = subprocess.run(command + ["backup", "--user", "sato", "--db", self.db, "--out", str(backup)],
                                  capture_output=True, text=True)
            self.assertEqual(made.returncode, 0, made.stderr)
            restored_result = subprocess.run(command + ["restore", "--from", str(backup), "--db", str(restored)],
                                             capture_output=True, text=True)
            self.assertEqual(restored_result.returncode, 0, restored_result.stderr)
            for path in (backup, restored):
                conn = sqlite3.connect(path)
                try:
                    self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                    self.assertEqual(conn.execute("SELECT count(*) FROM sessions").fetchone()[0], 0)
                finally:
                    conn.close()
            self.assertEqual(sqlite3.connect(backup).execute("SELECT count(*) FROM nodes").fetchone()[0],
                             sqlite3.connect(restored).execute("SELECT count(*) FROM nodes").fetchone()[0])

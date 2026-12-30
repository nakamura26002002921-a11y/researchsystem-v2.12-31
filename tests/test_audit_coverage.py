# tests/test_audit_coverage.py
# ============================================================
# Usage:
# ============================================================

"""読み書きと管理操作の監査記録が本文を含まないことを確認する。"""
import json
import sqlite3
import tempfile
from pathlib import Path

from features.commands import execute
from lib import admin
from lib.access import make_actor
from lib.db import connect
from tests.base import SeededCase


class AuditCoverageCase(SeededCase):
    def test_commands_and_admin_operations_are_audited_without_secrets(self):
        conn = connect(Path(self.db))
        try:
            admin.bootstrap(conn, "sato")
            conn.commit()
            actor = make_actor(conn, "sato", "cli")
            admin.add_user(conn, actor, "auditor", "audit-pass8")
            admin.add_project(conn, actor, "監査確認")
            admin.change_member(conn, actor, "監査確認", "auditor", True)
            admin.list_users(conn, actor)
            admin.list_projects(conn, actor)
            admin.set_password(conn, actor, "auditor", "audit-new-pass8")
            admin.change_member(conn, actor, "監査確認", "auditor", False)
            admin.disable_user(conn, actor, "auditor")
            conn.commit()
        finally:
            conn.close()

        target = self.ok("create_node", "sato", type="note", title="監査対象", body="秘密本文")
        self.ok("get_node", "sato", id=target["id"])
        self.ok("update_node", "sato", id=target["id"], version=1, body="更新本文")
        self.ok("visible", "sato", ids=[target["id"]])
        self.ok("projects", "sato")
        task = self.ok("create_node", "sato", type="task", title="監査タスク", visibility="lab",
                       attrs={"assignee": "suzuki", "state": "todo"})
        self.ok("set_task_state", "suzuki", id=task["id"], version=1, state="done")
        self.ok("tasks", "suzuki")
        discussion = self.ok("discuss", "sato", target=target["id"], title="監査議論", body="議論本文")
        self.ok("discussions", "sato", target=target["id"])
        e2 = self.find("suzuki", "E2 実験", title_starts="E2")
        dec = self.find("suzuki", "DEC", title_starts="DEC")
        self.ok("add_edge", "suzuki", src=e2, type="follows", dst=dec)
        self.ok("neighbors", "suzuki", id=e2)
        self.ok("trace", "suzuki", id=e2)
        proposal = self.ok("propose", "sato", payload={
            "type": "experiment", "title": "監査提案", "links": [{"type": "follows", "to": dec}],
        }, sources=[dec])
        self.ok("proposals", "sato")
        self.ok("decide", "sato", id=proposal["id"], approve=True)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "audit.md"
            path.write_text("---\nkey: audit-note\ntype: note\ntitle: 監査取り込み\n---\n取り込み本文", encoding="utf-8")
            self.ok("import_md", "sato", "import", dir=directory)
        self.ok("log_llm_send", "sato")

        with sqlite3.connect(self.db) as read:
            rows = read.execute("SELECT * FROM audit_log").fetchall()
        actions = {row[4] for row in rows}
        expected = {
            "admin_bootstrap", "user_add", "project_add", "member_add", "member_remove", "user_list",
            "project_list", "user_password", "user_disable", "create_node", "get_node", "update_node",
            "visible", "projects", "set_task_state", "tasks", "discuss", "discussions", "add_edge",
            "neighbors", "trace", "create_proposal", "proposals", "decide_proposal", "import_md", "llm_send",
        }
        self.assertTrue(expected <= actions, sorted(expected - actions))
        dump = json.dumps(rows, ensure_ascii=False)
        for secret in ("秘密本文", "更新本文", "議論本文", "audit-pass8", "audit-new-pass8"):
            self.assertNotIn(secret, dump)
        self.assertNotIn("token_hash", dump)
        self.assertNotIn(discussion["node"]["body"], dump)

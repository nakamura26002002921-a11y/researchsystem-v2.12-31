# tests/test_parallel_operations.py
# ============================================================
# Usage:
# ============================================================

"""5ワーカー相当の書き込みとバックアップを同時に実行する。"""
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from lib import admin, backup, discussions, nodes, proposals, tasks
from lib.access import LGError, make_actor
from lib.db import connect
from tests.base import SeededCase


class ParallelOperationsCase(SeededCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        conn = connect(Path(cls.db))
        try:
            admin.bootstrap(conn, "sato")
            conn.commit()
        finally:
            conn.close()

    def conn(self):
        return connect(Path(self.db))

    def create_fixture(self):
        conn = self.conn()
        try:
            actor = make_actor(conn, "sato", "cli")
            target = nodes.create_node(conn, actor, type="note", title="並行処理の対象", visibility="lab")
            task = nodes.create_node(conn, actor, type="task", title="並行処理のタスク",
                                     visibility="lab", attrs={"assignee": "suzuki", "state": "todo"})
            source = nodes.create_node(conn, actor, type="note", title="並行提案の根拠")
            proposal = proposals.create_proposal(
                conn, actor, {"type": "experiment", "title": "並行提案"}, [source["id"]])
            conn.commit()
            return target["id"], task["id"], proposal["id"]
        finally:
            conn.close()

    def run_worker(self, function):
        try:
            return function()
        except Exception:
            raise

    def test_five_workers_write_and_backup_without_corruption(self):
        target_id, task_id, proposal_id = self.create_fixture()
        barrier = threading.Barrier(5)
        backup_path = Path(self._tmp.name) / "parallel-backup.db"

        def state_worker():
            barrier.wait()
            conn = self.conn()
            try:
                result = tasks.set_state(conn, make_actor(conn, "suzuki", "cli"), task_id, 1, "done")
                conn.commit()
                return result["attrs"]["state"]
            finally:
                conn.close()

        def discussion_worker(title):
            barrier.wait()
            conn = self.conn()
            try:
                result = discussions.discuss(conn, make_actor(conn, "tanaka", "cli"),
                                             target_id, title, "並行書き込み")
                conn.commit()
                return result["node"]["id"]
            finally:
                conn.close()

        def decision_worker():
            barrier.wait()
            conn = self.conn()
            try:
                result = proposals.decide_proposal(conn, make_actor(conn, "sato", "cli"),
                                                  proposal_id, True)
                conn.commit()
                return result["status"]
            finally:
                conn.close()

        def backup_worker():
            barrier.wait()
            conn = self.conn()
            try:
                result = backup.backup(conn, make_actor(conn, "sato", "cli"), backup_path)
                return result["backup"]
            finally:
                conn.close()

        functions = [state_worker, lambda: discussion_worker("並行議論1"),
                     lambda: discussion_worker("並行議論2"), decision_worker, backup_worker]
        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(self.run_worker, functions))

        self.assertEqual(results[0], "done")
        self.assertEqual(results[3], "approved")
        self.assertTrue(backup_path.is_file())
        with sqlite3.connect(backup_path) as conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("SELECT count(*) FROM sessions").fetchone()[0], 0)
            self.assertGreater(conn.execute("SELECT count(*) FROM nodes").fetchone()[0], 3)

    def test_parallel_decision_has_one_winner(self):
        conn = self.conn()
        before = conn.execute("SELECT count(*) FROM nodes WHERE title='並行提案'").fetchone()[0]
        conn.close()
        _, _, proposal_id = self.create_fixture()
        barrier = threading.Barrier(2)

        def decide():
            barrier.wait()
            conn = self.conn()
            try:
                result = proposals.decide_proposal(conn, make_actor(conn, "sato", "cli"),
                                                  proposal_id, True)
                conn.commit()
                return ("approved", result["status"])
            except LGError as exc:
                conn.rollback()
                return ("error", str(exc))
            finally:
                conn.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: decide(), range(2)))

        self.assertEqual([item[0] for item in results].count("approved"), 1)
        self.assertEqual([item[0] for item in results].count("error"), 1)
        self.assertEqual([item[1] for item in results if item[0] == "error"], ["この提案は決定済みです"])
        conn = self.conn()
        try:
            after = conn.execute("SELECT count(*) FROM nodes WHERE title='並行提案'").fetchone()[0]
            self.assertEqual(after, before + 1)
        finally:
            conn.close()

# tests/test_concurrency.py
# ============================================================
# Usage:
# ============================================================

"""同時操作の不具合(A: 同じ version への編集 / B: 同じ提案への承認と却下)。
スレッドや sleep は使わず、読み取り直後に別の接続で書き込むよう差し替えて順序を固定する。"""
import unittest.mock as mock
from pathlib import Path

from lib import nodes, proposals
from lib.access import LGError, make_actor
from lib.db import connect
from tests.base import SeededCase


class ConcurrencyCase(SeededCase):
    def conn(self):
        return connect(Path(self.db))

    def query(self, sql, *args):
        con = self.conn()
        try:
            return con.execute(sql, args).fetchone()
        finally:
            con.close()

    def stale_once(self, module, name, interleave):
        """module の関数を1回だけ差し替え、元の関数の結果の直後に interleave() を実行して古い結果を返す。"""
        original = getattr(module, name)
        fired = []

        def wrapper(*args, **kwargs):
            result = original(*args, **kwargs)
            if not fired:
                fired.append(True)
                interleave()
            return result

        return mock.patch.object(module, name, wrapper)

    def other_conn_edit(self, fn, *args, **kwargs):
        other = self.conn()
        try:
            fn(other, *args, **kwargs)
            other.commit()
        finally:
            other.close()

    def test_a_same_version_update_conflicts(self):
        con = self.conn()
        actor = make_actor(con, "sato", "cli")
        node = nodes.create_node(con, actor, type="note", title="同時編集テスト")
        con.commit()

        def interleave():
            self.other_conn_edit(nodes.update_node, actor, node["id"], version=1, body="別の接続の編集")

        try:
            with self.stale_once(nodes, "visible_row", interleave):
                with self.assertRaises(LGError) as cm:
                    nodes.update_node(con, actor, node["id"], version=1, body="外側の編集")
            self.assertEqual(cm.exception.code, 409)
            con.rollback()
            row = self.query("SELECT version, body FROM nodes WHERE id=?", node["id"])
            self.assertEqual((row["version"], row["body"]), (2, "別の接続の編集"))
        finally:
            con.close()

    def _make_proposal(self, con, actor, title):
        src = nodes.create_node(con, actor, type="note", title=f"{title}の根拠")
        con.commit()
        p = proposals.create_proposal(con, actor, {"type": "experiment", "title": title}, [src["id"]])
        con.commit()
        return p

    def test_b1_reject_after_approval_fails(self):
        con = self.conn()
        actor = make_actor(con, "suzuki", "agent")
        p = self._make_proposal(con, actor, "承認後に却下される提案")

        def interleave():
            self.other_conn_edit(proposals.decide_proposal, actor, p["id"], approve=True)

        try:
            with self.stale_once(proposals, "get_proposal", interleave):
                with self.assertRaises(LGError) as cm:
                    proposals.decide_proposal(con, actor, p["id"], approve=False)
            self.assertEqual(str(cm.exception), "この提案は決定済みです")
            con.rollback()
            row = self.query("SELECT status FROM proposals WHERE id=?", p["id"])
            self.assertEqual(row["status"], "approved")
            count = self.query("SELECT count(*) FROM nodes WHERE title=?", "承認後に却下される提案")[0]
            self.assertEqual(count, 1)
        finally:
            con.close()

    def test_b2_approval_after_reject_fails(self):
        con = self.conn()
        actor = make_actor(con, "suzuki", "agent")
        p = self._make_proposal(con, actor, "却下後に承認される提案")

        def interleave():
            self.other_conn_edit(proposals.decide_proposal, actor, p["id"], approve=False)

        try:
            with self.stale_once(proposals, "get_proposal", interleave):
                with self.assertRaises(LGError) as cm:
                    proposals.decide_proposal(con, actor, p["id"], approve=True)
            self.assertEqual(str(cm.exception), "この提案は決定済みです")
            con.rollback()
            row = self.query("SELECT status FROM proposals WHERE id=?", p["id"])
            self.assertEqual(row["status"], "rejected")
            count = self.query("SELECT count(*) FROM nodes WHERE title=?", "却下後に承認される提案")[0]
            self.assertEqual(count, 0)
        finally:
            con.close()

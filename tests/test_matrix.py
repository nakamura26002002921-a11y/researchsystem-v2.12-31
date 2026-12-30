# tests/test_matrix.py
# ============================================================
# Usage:
# ============================================================

"""権限の全組み合わせ: visibility × sensitivity × プロジェクト × 閲覧者 × 上限。
get_node と search の両方で「期待どおり見える/見えない」を確認する(旧版の144ケース表に相当)。
"""
import itertools
import tempfile
import unittest
from pathlib import Path

from lib import nodes
from lib.access import Actor, LGError
from lib.auth import hash_password
from lib.db import connect

MEMBERS = {"p1": {"sato", "suzuki", "tanaka"}, "p2": {"sato", "suzuki"}}


def expected(visibility, sensitivity, project, viewer, cap):
    if visibility == "private":
        visible = viewer == "sato"  # 作成者は sato
    elif visibility == "project":
        visible = viewer in MEMBERS[project]
    else:
        visible = True
    return visible and (cap == "restricted" or sensitivity != "restricted")


class Matrix(unittest.TestCase):
    def test_all_combinations(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn = connect(Path(tmp) / "m.db")
            uid = {n: conn.execute("INSERT INTO users (name, password_hash) VALUES (?,?)", (n, hash_password("x"))).lastrowid
                   for n in ("sato", "suzuki", "tanaka", "admin")}
            conn.execute("UPDATE users SET is_admin = 1 WHERE name = 'admin'")
            pid = {k: conn.execute("INSERT INTO projects (name) VALUES (?)", (k,)).lastrowid for k in MEMBERS}
            for key, names in MEMBERS.items():
                for n in names:
                    conn.execute("INSERT INTO memberships VALUES (?,?)", (uid[n], pid[key]))
            owner = Actor(uid["sato"], "sato", "cli", "restricted")
            cases, checked = {}, 0
            for vis, sens, proj in itertools.product(("private", "project", "lab"), ("public", "internal", "restricted"), MEMBERS):
                marker = f"mx{vis}{sens}{proj}"
                node = nodes.create_node(conn, owner, type="note", title=f"matrix {marker}", project_id=pid[proj], visibility=vis, sensitivity=sens)
                cases[(vis, sens, proj)] = (marker, node["id"])
            for (vis, sens, proj), (marker, node_id) in cases.items():
                for viewer, cap in itertools.product(uid, ("internal", "restricted")):
                    actor = Actor(uid[viewer], viewer, "web", cap)
                    want = expected(vis, sens, proj, viewer, cap)
                    with self.subTest(vis=vis, sens=sens, proj=proj, viewer=viewer, cap=cap):
                        try:
                            nodes.get_node(conn, actor, node_id)
                            got_get = True
                        except LGError as exc:
                            self.assertEqual(exc.code, 404)
                            got_get = False
                        got_search = node_id in [n["id"] for n in nodes.search(conn, actor, marker)]
                        self.assertEqual((got_get, got_search), (want, want))
                        checked += 1
            self.assertEqual(checked, 9 * 2 * 4 * 2)
            conn.close()

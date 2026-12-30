# tests/test_import_proposals.py
# ============================================================
# Usage:
# ============================================================

"""取り込み(A1・外部編集・ロールバック)と提案(links・権限の引き継ぎ・二重承認)。"""
import json
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

from tests.base import ROOT, SeededCase


def md(key, title="タイトル", body="本文", extra=""):
    return f"---\nkey: {key}\ntype: note\ntitle: {title}\n{extra}---\n{body}\n"


class ImportCase(SeededCase):
    def import_dir(self, user, files):
        d = tempfile.mkdtemp()
        for name, text in files.items():
            (Path(d) / name).write_text(text, encoding="utf-8")
        return self.tool("import_md", user, dir=d)

    def count(self, sql, *args):
        con = sqlite3.connect(self.db)
        try:
            return con.execute(sql, args).fetchone()[0]
        finally:
            con.close()

    def test_a1_reimport_is_idempotent(self):
        before = (self.count("select count(*) from nodes"), self.count("select count(*) from edges"))
        code, report = self.tool("import_md", "suzuki", dir=str(ROOT / "seed" / "suzuki"))
        self.assertEqual(code, 0, report)
        self.assertEqual((report["created"], report["updated"]), (0, 0))
        self.assertEqual(before, (self.count("select count(*) from nodes"), self.count("select count(*) from edges")))

    def test_hand_edited_node_is_not_overwritten(self):
        self.import_dir("sato", {"a.md": md("edit-me", body="元の本文", extra="visibility: lab\n")})
        node = self.find("sato", "タイトル 元の本文")
        self.ok("update_node", "sato", id=node, version=1, visibility="private")  # 画面で private に絞った
        code, rep = self.import_dir("sato", {"a.md": md("edit-me", body="元の本文", extra="visibility: lab\n")})
        self.assertEqual((code, rep["skipped"]), (0, 1))
        self.assertTrue(rep["warnings"])
        self.assertEqual(self.ok("get_node", "sato", id=node)["visibility"], "private")  # lab に戻っていない

    def test_any_error_rolls_back_everything(self):
        n = self.count("select count(*) from nodes")
        code, rep = self.import_dir("sato", {"ok.md": md("rb-ok", title="ロールバック確認"), "bad.md": md("rb-bad", extra="links:\n  - {type: cites, to: no-such}\n")})
        self.assertEqual(code, 1)
        self.assertEqual(n, self.count("select count(*) from nodes"))

    def test_bad_front_matter_is_reported_not_crashed(self):
        for text in ("本文だけ", "---\nkey: [a, b]\ntype: note\ntitle: t\n---\nx", "---\nkey: k\ntype: ghost\ntitle: t\n---\nx",
                     "---\nkey: k\ntype: note\ntitle: t\nunknown: 1\n---\nx"):
            code, rep = self.import_dir("sato", {"x.md": text})
            self.assertEqual(code, 1)
            self.assertIn("x.md", rep["error"])  # ファイル名付きで報告される

    def test_type_change_rejected(self):
        self.import_dir("sato", {"t.md": md("type-key")})
        text = md("type-key").replace("type: note", "type: paper")
        self.assertEqual(self.import_dir("sato", {"t.md": text})[0], 1)

    def test_update_without_import_key_keeps_it(self):
        self.import_dir("sato", {"k.md": md("keep-key", title="保持テスト")})
        node = self.find("sato", "保持テスト")
        updated = self.ok("update_node", "sato", id=node, version=1, attrs={"memo": "手編集"})
        self.assertEqual(updated["attrs"], {"memo": "手編集", "import_key": "keep-key"})

    def test_import_key_change_and_addition_still_rejected(self):
        self.import_dir("sato", {"c.md": md("change-key", title="変更拒否テスト")})
        imported = self.find("sato", "変更拒否テスト")
        self.assertEqual(self.tool("update_node", "sato", id=imported, version=1, attrs={"import_key": "other"})[0], 1)
        manual = self.ok("create_node", "sato", type="note", title="手作成ノード")
        self.assertEqual(self.tool("update_node", "sato", id=manual["id"], version=1, attrs={"import_key": "new"})[0], 1)


class ProposalCase(SeededCase):
    def propose(self, user, sources, **payload):
        payload.setdefault("type", "experiment")
        payload.setdefault("title", "提案テスト")
        return self.tool("propose", user, "agent", payload=payload, sources=sources)

    def test_links_and_inherited_permissions(self):
        dec = self.find("suzuki", "DEC 決定")
        code, p = self.propose("suzuki", [dec], links=[{"type": "follows", "to": dec}], visibility="lab")
        self.assertEqual(code, 1)  # LLM は公開範囲を指定できない
        code, p = self.propose("suzuki", [dec], links=[{"type": "follows", "to": dec}])
        self.assertEqual(code, 0, p)
        done = self.ok("decide", "suzuki", id=p["id"], approve=True)
        node = self.ok("get_node", "suzuki", id=done["payload"]["approved_node_id"])
        src = self.ok("get_node", "suzuki", id=dec)
        self.assertEqual((node["visibility"], node["sensitivity"], node["project_id"]), (src["visibility"], src["sensitivity"], src["project_id"]))
        trace = self.ok("trace", "suzuki", id=node["id"])["nodes"]
        self.assertIn(dec, [n["id"] for n in trace])  # 提案ノードが根拠につながっている

    def test_link_target_must_be_a_source(self):
        dec, h1 = self.find("suzuki", "DEC 決定"), self.find("suzuki", "H1 仮説")
        self.assertEqual(self.propose("suzuki", [h1], links=[{"type": "follows", "to": dec}])[0], 1)
        self.assertEqual(self.propose("suzuki", [dec], links=[{"type": "tests", "to": dec}])[0], 1)  # 型の組み合わせ違反

    def test_import_key_in_proposal_rejected(self):
        dec = self.find("suzuki", "DEC 決定")
        self.assertEqual(self.propose("suzuki", [dec], attrs={"import_key": "x"})[0], 1)

    def test_invisible_source_rejected(self):
        secret = self.find("sato", "CANARY-PRIVATE-001")
        self.assertEqual(self.propose("tanaka", [secret])[1]["status"], 404)

    def test_only_requester_decides_and_only_once(self):
        dec = self.find("suzuki", "DEC 決定")
        p = self.propose("suzuki", [dec])[1]
        self.assertEqual(self.tool("decide", "sato", id=p["id"], approve=True)[1]["status"], 404)
        self.assertNotIn(p["id"], [x["id"] for x in self.ok("proposals", "sato")])  # 他人の提案は一覧にも出ない
        self.ok("decide", "suzuki", id=p["id"], approve=True)
        self.assertEqual(self.tool("decide", "suzuki", id=p["id"], approve=True)[0], 1)

    def test_list_shows_link_title_but_does_not_save_it(self):
        dec = self.ok("create_node", "sato", type="decision", title="リンク先の決定", visibility="lab")["id"]
        p = self.propose("suzuki", [dec], links=[{"type": "follows", "to": dec}])[1]
        listed = next(x for x in self.ok("proposals", "suzuki") if x["id"] == p["id"])
        self.assertEqual(listed["payload"]["links"][0]["to_title"], "リンク先の決定")
        con = sqlite3.connect(self.db)
        stored = con.execute("SELECT payload_json FROM proposals WHERE id=?", (p["id"],)).fetchone()[0]
        con.close()
        self.assertNotIn("to_title", stored)  # 一覧表示は payload に書き込まない
        done = self.ok("decide", "suzuki", id=p["id"], approve=True)
        self.assertNotIn("to_title", done["payload"]["links"][0])

    def test_list_link_title_is_null_when_invisible(self):
        dec = self.ok("create_node", "sato", type="decision", title="見えなくなるリンク先", visibility="lab")["id"]
        p = self.propose("suzuki", [dec], links=[{"type": "follows", "to": dec}])[1]
        self.ok("update_node", "sato", id=dec, version=1, visibility="private")
        listed = next(x for x in self.ok("proposals", "suzuki") if x["id"] == p["id"])
        self.assertIsNone(listed["payload"]["links"][0]["to_title"])

    def test_reject_creates_nothing_and_failed_approval_leaves_nothing(self):
        before = len(self.ok("search", "suzuki", q="拒否される提案"))
        dec = self.find("suzuki", "DEC 決定")
        p = self.propose("suzuki", [dec], title="拒否される提案")[1]
        self.ok("decide", "suzuki", id=p["id"], approve=False)
        self.assertEqual(len(self.ok("search", "suzuki", q="拒否される提案")), before)
        # 承認前に引用元が見えなくなる(sato が private にする)→ 承認は失敗し何も残らない
        node = self.ok("create_node", "sato", type="note", title="一時ノート", visibility="lab")
        p2 = self.propose("suzuki", [node["id"]], title="巻き込まれる提案")[1]
        self.ok("update_node", "sato", id=node["id"], version=1, visibility="private")
        self.assertEqual(self.tool("decide", "suzuki", id=p2["id"], approve=True)[0], 1)
        self.assertEqual(self.ok("search", "suzuki", q="巻き込まれる提案"), [])
        self.assertIn(p2["id"], [x["id"] for x in self.ok("proposals", "suzuki", status="pending")])  # 承認失敗後も pending のまま

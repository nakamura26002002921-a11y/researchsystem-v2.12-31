# tests/test_static_security.py
# ============================================================
# Usage:
# ============================================================

"""静的画面の安全なDOM操作、配信、タスク・議論APIの境界を確認する。"""
import re
import unittest
from pathlib import Path

try:
    from fastapi.testclient import TestClient
except ImportError:  # pragma: no cover
    TestClient = None

from tests.base import PASSWORDS, SeededCase

ROOT = Path(__file__).resolve().parents[1]


class StaticSource(unittest.TestCase):
    def test_static_files_avoid_html_string_execution(self):
        forbidden = re.compile(r"\b(innerHTML|insertAdjacentHTML|eval|Function|outerHTML)\b")
        for path in (ROOT / "web" / "static").glob("*"):
            if path.is_file() and path.suffix in (".js", ".html"):
                with self.subTest(path=path.name):
                    self.assertIsNone(forbidden.search(path.read_text(encoding="utf-8")), path.name)


@unittest.skipIf(TestClient is None, "fastapi未インストール")
class StaticWeb(SeededCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from features.web import app
        cls.app = app

    def logged(self, name="sato"):
        client = TestClient(self.app, base_url="http://127.0.0.1:8000")
        response = client.post("/api/login", json={"name": name, "password": PASSWORDS[
            f"LABGRAPH_INITIAL_PASSWORD_{name.upper()}"]})
        self.assertEqual(response.status_code, 200, response.text)
        return client

    def test_all_static_files_are_served(self):
        client = TestClient(self.app, base_url="http://127.0.0.1:8000")
        for path in (ROOT / "web" / "static").glob("*"):
            if not path.is_file():
                continue
            url = "/" if path.name == "index.html" else f"/{path.name}"
            with self.subTest(path=path.name):
                response = client.get(url)
                self.assertEqual(response.status_code, 200, path.name)
                self.assertTrue(response.content)

    def test_task_and_discussion_api_require_session_content_type_and_visibility(self):
        anonymous = TestClient(self.app, base_url="http://127.0.0.1:8000")
        self.assertEqual(anonymous.post("/api/tasks", json={}).status_code, 401)
        self.assertEqual(anonymous.post("/api/nodes/N-ZZZZZZ/discussions", json={}).status_code, 401)
        sato = self.logged()
        self.assertEqual(
            sato.post("/api/tasks", content="x", headers={"content-type": "text/plain"}).status_code, 415)
        self.assertEqual(sato.post("/api/nodes/N-ZZZZZZ/discussions", content="x",
                                   headers={"content-type": "text/plain"}).status_code, 415)
        task = sato.post("/api/tasks", json={
            "title": "非公開タスク", "assignee": "sato", "visibility": "private", "state": "todo",
        })
        self.assertEqual(task.status_code, 201, task.text)
        tanaka = self.logged("tanaka")
        self.assertEqual(tanaka.patch(f"/api/tasks/{task.json()['id']}/state",
                                      json={"version": 1, "state": "done"}).status_code, 404)
        private_id = self.find("sato", "CANARY-PRIVATE-001")
        self.assertEqual(tanaka.post(f"/api/nodes/{private_id}/discussions",
                                     json={"title": "権限外", "body": "本文"}).status_code, 404)

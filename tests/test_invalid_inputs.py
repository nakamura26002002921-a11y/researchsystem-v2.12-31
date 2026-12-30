# tests/test_invalid_inputs.py
# ============================================================
# Usage:
# ============================================================

"""異常入力が内部エラーや内部情報の漏えいにならないことを確認する。"""
import unittest

from features.commands import COMMANDS, REQUIRED, execute
from tests.base import PASSWORDS, SeededCase


class CommandInputCase(SeededCase):
    def test_all_commands_reject_malformed_json_without_500(self):
        for name in COMMANDS:
            with self.subTest(command=name):
                result = execute(name, "sato", "{")
                self.assertNotEqual(result.get("status"), 500, result)
                if "error" in result:
                    self.assertGreaterEqual(result["status"], 400)
                    self.assertLess(result["status"], 500)

    def test_required_arguments_and_types_are_client_errors(self):
        for name, command in COMMANDS.items():
            required = {key: "" for key, (_, default) in command.params.items() if default is REQUIRED}
            if not required:
                continue
            with self.subTest(command=name):
                result = execute(name, "sato", {})
                self.assertGreaterEqual(result.get("status", 200), 400, result)
                self.assertLess(result.get("status", 599), 500, result)
        cases = (
            ("search", {"q": 12}),
            ("get_node", {"id": 12}),
            ("set_task_state", {"id": "N-ZZZZZZ", "version": "x", "state": "done"}),
            ("decide", {"id": "P-ZZZZZZ", "approve": "yes"}),
        )
        for name, params in cases:
            with self.subTest(command=name):
                result = execute(name, "sato", params)
                self.assertEqual(result.get("status"), 400, result)

    def test_invalid_date_and_long_text_do_not_return_500(self):
        invalid = execute("create_node", "sato", {
            "type": "task", "title": "日付検証", "visibility": "lab",
            "attrs": {"assignee": "suzuki", "state": "todo", "due": "2026-99-99"},
        })
        self.assertGreaterEqual(invalid.get("status", 200), 400)
        self.assertLess(invalid.get("status", 599), 500)
        long_text = execute("create_node", "sato", {"type": "note", "title": "x" * 10000})
        self.assertNotEqual(long_text.get("status"), 500, long_text)


@unittest.skipUnless(__import__("fastapi", fromlist=["TestClient"]), "fastapi未インストール")
class WebInputCase(SeededCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from fastapi.testclient import TestClient
        from features.web import app
        cls.client_type = TestClient
        cls.app = app

    def client(self):
        client = self.client_type(self.app, base_url="http://127.0.0.1:8000")
        response = client.post(
            "/api/login", json={"name": "sato", "password": PASSWORDS["LABGRAPH_INITIAL_PASSWORD_SATO"]})
        self.assertEqual(response.status_code, 200, response.text)
        return client

    def assert_client_error(self, response):
        self.assertGreaterEqual(response.status_code, 400, response.text)
        self.assertLess(response.status_code, 500, response.text)
        self.assertNotIn("Traceback", response.text)
        self.assertNotIn("sqlite", response.text.lower())

    def test_web_apis_reject_invalid_json_missing_fields_and_types(self):
        client = self.client()
        cases = (
            client.post("/api/nodes", content=b"{", headers={"content-type": "application/json"}),
            client.post("/api/nodes", json={"type": "note"}),
            client.patch("/api/nodes/N-ZZZZZZ", json={"version": "x"}),
            client.post("/api/edges", json={"src_id": "N-ZZZZZZ"}),
            client.post("/api/chat", content=b"{", headers={"content-type": "application/json"}),
            client.post("/api/chat", json={"workflow": "explain_decision"}),
            client.post("/api/proposals/P-ZZZZZZ/decide", content=b"{", headers={"content-type": "application/json"}),
            client.post("/api/tasks", json={"title": "欠けたタスク"}),
            client.post("/api/tasks", json={"title": "不正日付", "assignee": "suzuki", "due": "2026-99-99"}),
            client.patch("/api/tasks/N-ZZZZZZ/state", json={"version": "x", "state": "done"}),
            client.post("/api/nodes/N-ZZZZZZ/discussions", json={"body": "題名なし"}),
            client.post("/api/password", json={"current_password": "x"}),
        )
        for response in cases:
            with self.subTest(status=response.status_code):
                self.assert_client_error(response)

    def test_web_read_routes_handle_empty_long_and_invalid_parameters(self):
        client = self.client()
        responses = (
            client.get("/api/search", params={"q": ""}),
            client.get("/api/search", params={"q": "x" * 10000}),
            client.get("/api/nodes/N-ZZZZZZ"),
            client.get("/api/nodes/N-ZZZZZZ/neighbors"),
            client.get("/api/nodes/N-ZZZZZZ/trace", params={"depth": "x"}),
            client.get("/api/tasks", params={"state": "invalid"}),
            client.get("/api/nodes/N-ZZZZZZ/discussions"),
        )
        for response in responses:
            with self.subTest(status=response.status_code):
                self.assertNotEqual(response.status_code, 500, response.text)
                if response.status_code >= 400:
                    self.assert_client_error(response)

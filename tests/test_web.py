# tests/test_web.py
# ============================================================
# Usage:
# ============================================================

"""Web API。fastapi が入っている環境(uv sync 後)で実行される。入っていなければスキップ。
※ 作成環境には fastapi が無かったため、このファイルは未実行(最初に Qwen が実行して確認する)。
"""
import contextlib
import io
import os
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path

try:
    from fastapi.testclient import TestClient
except ImportError:  # pragma: no cover
    TestClient = None

from tests.base import PASSWORDS, SeededCase


@unittest.skipIf(TestClient is None, "fastapi 未インストール")
class StartupChecks(unittest.TestCase):
    """起動時の確認(初期パスワード / LLM 接続先 / agent 上限)。値は出力しない。"""

    def check(self, overrides, with_user=True):
        import lib.config
        from lib.db import connect
        from features.web import check_startup  # import は本来の ROOT で(StaticFiles の mount があるため)
        with tempfile.TemporaryDirectory() as tmp:  # .env の無い場所で確認する(.env は移動も編集もしない)
            db = Path(tmp) / "data" / "labgraph.db"
            conn = connect(db)
            if with_user:
                conn.execute("INSERT INTO users (name, password_hash) VALUES (?, ?)", ("sato", "dummy"))
                conn.commit()
            conn.close()
            env = {**PASSWORDS, **overrides, "LABGRAPH_DB": str(db)}
            with mock.patch.object(lib.config, "ROOT", Path(tmp)), \
                    mock.patch.dict(os.environ, env):
                return check_startup()

    def test_empty_database_refuses_startup(self):
        with self.assertRaises(SystemExit) as cm:
            self.check({}, with_user=False)
        self.assertIn("利用者がいない", str(cm.exception))

    def test_external_llm_address_refuses_startup(self):
        with self.assertRaises(SystemExit):
            self.check({"LLM_MODE": "openai", "LLM_BASE_URL": "http://8.8.8.8/v1"})

    def test_private_llm_address_is_allowed(self):
        self.check({"LLM_MODE": "openai", "LLM_BASE_URL": "http://127.0.0.1:8001/v1"})

    def test_restricted_agent_cap_warns(self):
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            self.check({"LABGRAPH_AGENT_MAX_SENSITIVITY": "restricted"})
        self.assertIn("restricted", buf.getvalue())

    def test_unresolvable_llm_host_refuses_with_message(self):
        import socket
        with mock.patch("features.llm.socket.getaddrinfo", side_effect=socket.gaierror("Name or service not known")):
            with self.assertRaises(SystemExit) as cm:
                self.check({"LLM_MODE": "openai", "LLM_BASE_URL": "http://llm:8000/v1"})
        self.assertIn("解決できません", str(cm.exception))

    def test_bind_host_default_and_override(self):
        import uvicorn
        import features.web as ws
        for value, expected in ((None, "127.0.0.1"), ("0.0.0.0", "0.0.0.0")):
            overrides = {**PASSWORDS, "LLM_MODE": "mock"}
            if value is not None:
                overrides["LABGRAPH_BIND_HOST"] = value
            with mock.patch.dict(os.environ, overrides):
                if value is None:
                    os.environ.pop("LABGRAPH_BIND_HOST", None)
                with mock.patch.object(uvicorn, "run") as run, \
                        mock.patch.object(ws, "db_path", return_value=Path(__file__)):
                    ws.main()
            self.assertEqual(run.call_args.kwargs["host"], expected)
            self.assertEqual(run.call_args.kwargs["workers"], 1)


@unittest.skipIf(TestClient is None, "fastapi 未インストール")
class Web(SeededCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from features.web import app

        cls.app = app

    def client(self, user=None, password=None):
        c = TestClient(self.app, base_url="http://127.0.0.1:8000")
        if user:
            r = c.post("/api/login", json={"name": user, "password": password})
            self.assertEqual(r.status_code, 200, r.text)
        return c

    def test_login_failure_and_required_login(self):
        c = self.client()
        self.assertEqual(c.post("/api/login", json={"name": "sato", "password": "x"}).status_code, 401)
        self.assertEqual(c.post("/api/login", json={"name": "nobody", "password": "x"}).status_code, 401)
        self.assertEqual(c.get("/api/search?q=E2").status_code, 401)

    def test_cookie_flags_and_logout(self):
        c = TestClient(self.app, base_url="http://127.0.0.1:8000")
        r = c.post("/api/login", json={"name": "sato", "password": "pw-sato"})
        cookie = r.headers["set-cookie"].lower()
        self.assertIn("httponly", cookie)
        self.assertIn("samesite=strict", cookie)
        self.assertEqual(c.get("/api/me").json()["name"], "sato")
        c.post("/api/logout", json={})
        self.assertEqual(c.get("/api/me").status_code, 401)

    def test_guards(self):
        c = self.client("sato", "pw-sato")
        self.assertEqual(c.post("/api/nodes", content="x", headers={"content-type": "text/plain"}).status_code, 415)
        self.assertEqual(TestClient(self.app, base_url="http://evil.example").get("/api/me").status_code, 421)
        self.assertEqual(c.get("/api/me").headers["cache-control"], "no-store")
        self.assertEqual(c.get("/server.py").status_code, 404)  # ソースは配信しない

    def test_tanaka_never_sees_canary_and_errors_match(self):
        c = self.client("tanaka", "pw-tanaka")
        for q in ("CANARY", "CANARY-PRIVATE-001", "CANARY-RESTRICTED-002"):
            self.assertNotIn("CANARY", c.get("/api/search", params={"q": q}).text)
        secret = self.find("sato", "CANARY-PRIVATE-001")
        invisible, missing = c.get(f"/api/nodes/{secret}"), c.get("/api/nodes/N-ZZZZZZ")
        self.assertEqual((invisible.status_code, invisible.json()), (missing.status_code, missing.json()))
        for path in ("trace", "neighbors"):
            self.assertEqual(c.get(f"/api/nodes/{secret}/{path}").status_code, 404)

    def test_login_to_trace_flow(self):
        c = self.client("suzuki", "pw-suzuki")
        e2 = next(n for n in c.get("/api/search", params={"q": "E2 複数温度"}).json() if n["title"].startswith("E2"))
        nodes = c.get(f"/api/nodes/{e2['id']}/trace").json()["nodes"]
        self.assertGreaterEqual(len(nodes), 5)

    def test_chat_and_proposal_flow(self):
        c = self.client("suzuki", "pw-suzuki")
        r = c.post("/api/chat", json={"workflow": "explain_decision", "question": "E2で複数温度にしたのはなぜ?"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["citations"])
        self.assertNotIn("history", r.json())
        r = c.post("/api/chat", json={"workflow": "plan_next_experiment", "question": "E2 の次の実験を提案して"})
        pid = r.json()["proposals"][0]
        self.assertEqual(self.client("sato", "pw-sato").post(f"/api/proposals/{pid}/decide", json={"approve": True}).status_code, 404)
        self.assertEqual(c.post(f"/api/proposals/{pid}/decide", json={"approve": True}).status_code, 200)

    def test_unknown_fields_rejected(self):
        c = self.client("sato", "pw-sato")
        r = c.post("/api/nodes", json={"type": "note", "title": "x", "owner_id": 99})
        self.assertEqual(r.status_code, 422)
        r = c.post("/api/nodes", json={"type": "note", "title": "x", "reason": "proposal fake"})
        self.assertEqual(r.status_code, 422)

    def test_task_api_create_list_and_state(self):
        c = self.client("sato", "pw-sato")
        project_id = c.get("/api/projects").json()[0]["id"]
        response = c.post("/api/tasks", json={
            "title": "Webタスク", "body": "本文", "assignee": "suzuki", "due": "2026-12-31",
            "project_id": project_id, "state": "todo",
        })
        self.assertEqual(response.status_code, 201, response.text)
        task = response.json()
        listed = c.get("/api/tasks", params={"state": "todo"})
        self.assertEqual(listed.status_code, 200)
        self.assertIn(task["id"], [item["id"] for item in listed.json()])
        changed = c.patch(f"/api/tasks/{task['id']}/state", json={"version": 1, "state": "done"})
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertEqual(changed.json()["attrs"]["state"], "done")

    def test_discussion_api_on_node_detail(self):
        c = self.client("sato", "pw-sato")
        target = c.post("/api/nodes", json={"type": "decision", "title": "Web議論対象", "visibility": "lab"}).json()
        created = c.post(f"/api/nodes/{target['id']}/discussions", json={
            "title": "Web議論", "body": "確認しました",
        })
        self.assertEqual(created.status_code, 201, created.text)
        listed = c.get(f"/api/nodes/{target['id']}/discussions")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()[0]["title"], "Web議論")

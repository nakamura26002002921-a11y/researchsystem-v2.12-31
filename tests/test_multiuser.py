# tests/test_multiuser.py
# ============================================================
# Usage:
# ============================================================

"""Phase 7: 管理者CLI、プロジェクト、Web認証、同時利用の実サーバー試験。"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from tests.base import ROOT


class Multiuser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db = str(Path(cls.tmp.name) / "multi.db")
        cls.port = cls.free_port()
        cls.env = os.environ.copy()
        cls.env.update({
            "LABGRAPH_DB": cls.db,
            "LABGRAPH_INITIAL_PASSWORD_SATO": "pw-sato",
            "LABGRAPH_INITIAL_PASSWORD_SUZUKI": "pw-suzuki",
            "LABGRAPH_INITIAL_PASSWORD_TANAKA": "pw-tanaka",
            "LLM_MODE": "mock",
            "LABGRAPH_BIND_HOST": "127.0.0.1",
        })
        cls.run_process("seed", "--reset")
        cls.server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "features.web:app", "--host", "127.0.0.1",
             "--port", str(cls.port)], cwd=ROOT, env=cls.env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.wait_server()

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "server"):
            cls.server.terminate()
            cls.server.wait(timeout=10)
        cls.tmp.cleanup()

    @classmethod
    def free_port(cls):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            return sock.getsockname()[1]

    @classmethod
    def wait_server(cls):
        url = f"http://127.0.0.1:{cls.port}/api/me"
        for _ in range(60):
            try:
                response = httpx.get(url, timeout=0.2)
                if response.status_code == 401:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.1)
        raise RuntimeError("テスト用Webサーバーが起動しません")

    @classmethod
    def run_process(cls, *args, input_text=None):
        command = [sys.executable, str(ROOT / "labgraph.py"), *args]
        if args[0] != "seed":
            command += ["--db", cls.db]
        result = subprocess.run(command, input=input_text, text=True, capture_output=True, env=cls.env)
        return result

    @classmethod
    def cli(cls, command, user=None, name=None, project=None, password=None):
        args = [command]
        if user:
            args += ["--user", user]
        if name:
            args += ["--name", name]
        if project:
            args += ["--project", project]
        result = cls.run_process(*args, input_text=(password + "\n") if password else None)
        if result.returncode != 0:
            raise AssertionError(result.stderr + result.stdout)
        return json.loads(result.stdout)

    @classmethod
    def login(cls, name, password):
        client = httpx.Client(base_url=f"http://127.0.0.1:{cls.port}")
        response = client.post("/api/login", json={"name": name, "password": password})
        if response.status_code != 200:
            client.close()
            raise AssertionError(response.text)
        return client

    def test_b1_admin_adds_user_and_web_logs_in_without_restart(self):
        self.cli("admin-bootstrap", name="sato")
        self.cli("user-add", user="sato", name="alice", password="alice-pass8")
        type(self).alice = self.login("alice", "alice-pass8")
        self.assertEqual(self.alice.get("/api/me").json()["name"], "alice")

    def test_b2_membership_controls_search_get_trace_and_history(self):
        self.cli("project-add", user="sato", project="phase7")
        self.cli("member-add", user="sato", project="phase7", name="sato")
        self.cli("member-add", user="sato", project="phase7", name="alice")
        projects = self.cli("project-list", user="sato")["projects"]
        project_id = next(item["id"] for item in projects if item["name"] == "phase7")
        admin = self.login("sato", "pw-sato")
        node = admin.post("/api/nodes", json={
            "type": "note", "title": "phase7 shared history", "body": "架空の共有記録",
            "project_id": project_id, "visibility": "project", "sensitivity": "internal",
        })
        self.assertEqual(node.status_code, 201, node.text)
        type(self).project_node = node.json()
        node_id = self.project_node["id"]
        self.assertTrue(any(item["id"] == node_id for item in self.alice.get(
            "/api/search", params={"q": "phase7"}).json()))
        self.assertEqual(self.alice.get(f"/api/nodes/{node_id}").status_code, 200)
        self.assertEqual(self.alice.get(f"/api/nodes/{node_id}/trace").status_code, 200)
        chat = self.alice.post("/api/chat", json={"workflow": "explain_decision", "question": "phase7"})
        self.assertEqual(chat.status_code, 200, chat.text)
        self.cli("member-remove", user="sato", project="phase7", name="alice")
        self.assertFalse(self.alice.get("/api/search", params={"q": "phase7"}).json())
        for path in ("", "/trace"):
            self.assertEqual(self.alice.get(f"/api/nodes/{node_id}{path}").status_code, 404)
        continued = self.alice.post("/api/chat", json={"workflow": "explain_decision", "question": "続き"})
        self.assertEqual(continued.status_code, 200, continued.text)
        self.assertTrue(continued.json()["history_dropped"])
        admin.close()

    def test_b3_password_change_keeps_current_and_expires_other_sessions(self):
        other = self.login("alice", "alice-pass8")
        response = self.alice.post("/api/password", json={
            "current_password": "alice-pass8", "new_password": "alice-new8",
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.alice.get("/api/me").status_code, 200)
        self.assertEqual(other.get("/api/me").status_code, 401)
        old = httpx.Client(base_url=f"http://127.0.0.1:{self.port}")
        new = httpx.Client(base_url=f"http://127.0.0.1:{self.port}")
        self.assertEqual(old.post("/api/login", json={"name": "alice", "password": "alice-pass8"}).status_code, 401)
        self.assertEqual(new.post("/api/login", json={"name": "alice", "password": "alice-new8"}).status_code, 200)
        other.close()
        old.close()
        new.close()

    def test_b4_disable_expires_sessions_and_keeps_records(self):
        disabled = self.login("alice", "alice-new8")
        type(self).disabled = disabled
        self.cli("user-disable", user="sato", name="alice")
        self.assertEqual(disabled.get("/api/me").status_code, 401)
        login = httpx.Client(base_url=f"http://127.0.0.1:{self.port}")
        result = login.post("/api/login", json={"name": "alice", "password": "alice-new8"})
        self.assertEqual(result.status_code, 401)
        admin = self.login("sato", "pw-sato")
        self.assertEqual(admin.get(f"/api/nodes/{self.project_node['id']}").status_code, 200)
        admin.close()
        login.close()

    def test_b5_non_admin_and_application_routes_cannot_manage_users(self):
        result = self.run_process("user-list", "--user", "suzuki")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["status"], 403)
        suzuki = self.login("suzuki", "pw-suzuki")
        self.assertEqual(suzuki.get("/api/admin/users").status_code, 404)
        from features.agent_tools import TOOL_SPECS
        self.assertFalse(any("admin" in name or "member" in name for name in TOOL_SPECS))
        routes = __import__("features.web", fromlist=["app"]).app.routes
        self.assertFalse(any("admin" in getattr(route, "path", "") for route in routes))
        suzuki.close()

    def test_b6_five_concurrent_users_create_edit_and_same_version_conflicts(self):
        users = []
        for index in range(5):
            name = f"worker{index}"
            password = f"worker-pass-{index}"
            self.cli("user-add", user="sato", name=name, password=password)
            users.append((name, password))

        def work(item):
            name, password = item
            client = self.login(name, password)
            search = client.get("/api/search", params={"q": "phase7"})
            created = client.post("/api/nodes", json={
                "type": "note", "title": f"concurrent {name}", "body": "同時利用",
                "visibility": "private", "sensitivity": "internal",
            })
            node = created.json()
            edited = client.patch(f"/api/nodes/{node['id']}", json={"version": 1, "title": f"edited {name}"})
            client.close()
            return search.status_code, created.status_code, edited.status_code

        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(work, users))
        self.assertEqual(results, [(200, 201, 200)] * 5)

        clients = [self.login("sato", "pw-sato") for _ in range(2)]
        node_id = self.project_node["id"]
        barrier = threading.Barrier(2)

        def edit(client, title):
            barrier.wait()
            return client.patch(f"/api/nodes/{node_id}", json={"version": 1, "title": title}).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(lambda pair: edit(*pair), zip(clients, ("race-a", "race-b"))))
        for client in clients:
            client.close()
        self.assertEqual(sorted(statuses), [200, 409])

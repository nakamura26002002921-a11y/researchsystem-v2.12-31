# tests/test_smoke.py
# ============================================================
# Usage:
# ============================================================

import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PASSWORDS = {
    "LABGRAPH_INITIAL_PASSWORD_SATO": "pw-sato",
    "LABGRAPH_INITIAL_PASSWORD_SUZUKI": "pw-suzuki",
    "LABGRAPH_INITIAL_PASSWORD_TANAKA": "pw-tanaka",
}


class SmokeScript(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db = str(Path(cls.tmp.name) / "smoke.db")
        cls.env = {**os.environ, **PASSWORDS, "LABGRAPH_DB": cls.db}
        seeded = subprocess.run([sys.executable, "labgraph.py", "seed", "--reset"], cwd=ROOT,
                                env=cls.env, capture_output=True, text=True)
        if seeded.returncode:
            raise AssertionError(seeded.stderr)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            cls.port = sock.getsockname()[1]
        cls.server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "features.web:app", "--host", "127.0.0.1", "--port", str(cls.port)],
            cwd=ROOT, env=cls.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        url = f"http://127.0.0.1:{cls.port}/"
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if cls.server.poll() is not None:
                raise AssertionError("サーバーが起動直後に終了しました")
            try:
                urllib.request.urlopen(url, timeout=0.2).close()
                break
            except (OSError, urllib.error.URLError):
                time.sleep(0.05)
        else:
            raise AssertionError("サーバーに接続できません")

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        try:
            cls.server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            cls.server.kill()
        cls.tmp.cleanup()

    def run_smoke(self, env):
        return subprocess.run(
            [sys.executable, "deploy/smoke.py", "--url", f"http://127.0.0.1:{self.port}"],
            cwd=ROOT, env=env, capture_output=True, text=True,
        )

    def test_running_server_passes(self):
        result = self.run_smoke(self.env)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("NG:", result.stdout)

    def test_wrong_password_fails(self):
        env = {**self.env, "LABGRAPH_INITIAL_PASSWORD_SATO": "wrong-password"}
        result = self.run_smoke(env)
        self.assertEqual(result.returncode, 1)
        self.assertIn("NG: 3利用者のログインと Cookie", result.stdout)


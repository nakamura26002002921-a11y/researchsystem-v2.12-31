# deploy/smoke.py
# ============================================================
# Usage:
# ============================================================

"""HTTP smoke test for a running LabGraph server (standard library only)."""
import argparse
import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
USERS = ("SATO", "SUZUKI", "TANAKA")


def password(name: str) -> str:
    key = f"LABGRAPH_INITIAL_PASSWORD_{name.upper()}"
    value = os.environ.get(key)
    if value:
        return value
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip().strip("'\"")
    raise RuntimeError(f"{key} が見つかりません")


class Client:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def request(self, path: str, method="GET", body=None, headers=None):
        data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode())
        request = urllib.request.Request(self.base + path, data=data, method=method)
        if body is not None:
            request.add_header("Content-Type", "application/json")
        for key, value in (headers or {}).items():
            request.add_header(key, value)
        try:
            with self.opener.open(request, timeout=20) as response:
                return response.status, response.read(), response.headers
        except urllib.error.HTTPError as error:
            return error.code, error.read(), error.headers

    def json(self, path, method="GET", body=None, headers=None):
        status, raw, response_headers = self.request(path, method, body, headers)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            data = None
        return status, data, response_headers


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=None)
    args = parser.parse_args()
    base_url = args.url or f"http://127.0.0.1:{os.environ.get('LABGRAPH_PROXY_PORT', '8000')}"
    results = []

    def check(label, function):
        try:
            function()
            results.append((label, True))
        except Exception:
            results.append((label, False))

    clients = {}
    check("静的ファイル", lambda: _static(Client(base_url)))
    check("未ログイン API", lambda: _unauthenticated(Client(base_url)))
    check("誤パスワード", lambda: _wrong_password(Client(base_url)))
    check("3利用者のログインと Cookie", lambda: _logins(base_url, clients))
    check("E2 の来歴", lambda: _trace(clients["SUZUKI"]))
    check("チャットの引用検証", lambda: _chat(clients["SUZUKI"]))
    check("CANARY の可視性", lambda: _canary(base_url, clients))
    check("HTTP ガード", lambda: _guards(base_url, clients["SATO"]))

    failed = False
    for label, ok in results:
        print(f"{'OK' if ok else 'NG'}: {label}")
        failed |= not ok
    return 1 if failed else 0


def _static(client):
    for path in ("/", "/chat.js", "/app.js", "/api.js", "/views.js", "/style.css"):
        status, _, _ = client.request(path)
        if status != 200:
            raise AssertionError(path)


def _unauthenticated(client):
    for path in ("/api/me", "/api/search?q=E2"):
        status, _, _ = client.request(path)
        if status != 401:
            raise AssertionError(path)


def _wrong_password(client):
    status, _, _ = client.json("/api/login", "POST", {"name": "sato", "password": "wrong-password"})
    if status != 401:
        raise AssertionError(status)


def _logins(base, clients):
    for name in USERS:
        client = Client(base)
        status, _, headers = client.json("/api/login", "POST", {"name": name.lower(), "password": password(name)})
        if status != 200:
            raise AssertionError(name)
        if name == "SATO":
            cookies = " ".join(headers.get_all("Set-Cookie") or []).lower()
            if "httponly" not in cookies or "samesite=strict" not in cookies:
                raise AssertionError("cookie flags")
        clients[name] = client


def _trace(client):
    status, hits, _ = client.json("/api/search?q=E2")
    if status != 200 or not isinstance(hits, list):
        raise AssertionError("search")
    e2 = next((node for node in hits if node.get("title", "").startswith("E2")), None)
    if not e2:
        raise AssertionError("E2")
    status, trace, _ = client.json(f"/api/nodes/{e2['id']}/trace?direction=why")
    titles = {node.get("title", "") for node in (trace or {}).get("nodes", [])}
    required = ("DEC", "R1", "E1", "H1")
    if status != 200 or not all(any(title.startswith(prefix) for title in titles) for prefix in required):
        raise AssertionError("provenance")


def _chat(client):
    status, data, _ = client.json("/api/chat", "POST", {
        "workflow": "explain_decision", "question": "E2で複数温度にしたのはなぜ?"
    })
    if status != 200 or not data or not data.get("citations") or data.get("unverified"):
        raise AssertionError("citations")


def _find_id(client, query):
    status, data, _ = client.json("/api/search?" + urllib.parse.urlencode({"q": query}))
    if status != 200 or not data:
        raise AssertionError(query)
    return data[0]["id"]


def _canary(base, clients):
    private_id = _find_id(clients["SATO"], "CANARY-PRIVATE-001")
    restricted_id = _find_id(clients["SUZUKI"], "CANARY-RESTRICTED-002")
    tanaka = clients["TANAKA"]
    for query in ("CANARY", "CANARY-PRIVATE-001", "CANARY-RESTRICTED-002"):
        status, data, _ = tanaka.json("/api/search?" + urllib.parse.urlencode({"q": query}))
        if status != 200 or "CANARY" in json.dumps(data, ensure_ascii=False):
            raise AssertionError(query)
    missing_status, missing, _ = tanaka.json("/api/nodes/N-ZZZZZZ")
    for node_id in (private_id, restricted_id):
        status, hidden, _ = tanaka.json(f"/api/nodes/{node_id}")
        if (status, hidden) != (missing_status, missing):
            raise AssertionError(node_id)


def _guards(base, client):
    fresh = Client(base)
    status, _, _ = fresh.request("/api/me", headers={"Host": "evil.example"})
    if status != 421:
        raise AssertionError("host")
    status, _, _ = fresh.request("/api/nodes", "POST", b"x", {"Content-Type": "text/plain"})
    if status != 415:
        raise AssertionError("content type")
    status, _, headers = client.request("/api/me")
    if status != 200 or headers.get("Cache-Control", "").lower() != "no-store":
        raise AssertionError("cache")
    status, _, _ = client.json("/api/logout", "POST", {})
    if status != 200 or client.request("/api/me")[0] != 401:
        raise AssertionError("logout")
    if fresh.request("/server.py")[0] != 404:
        raise AssertionError("source")


if __name__ == "__main__":
    sys.exit(main())

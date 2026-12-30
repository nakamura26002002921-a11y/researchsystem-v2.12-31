# tests/test_llm_openai.py
# ============================================================
# Usage:
# ============================================================

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from tests.base import ROOT, SeededCase


class StubHandler(BaseHTTPRequestHandler):
    requests = []
    redirected_requests = 0
    redirect_status = 307
    mode = "normal"

    def do_POST(self):
        if self.path == "/redirected":
            type(self).redirected_requests += 1
        length = int(self.headers["Content-Length"])
        body = json.loads(self.rfile.read(length))
        type(self).requests.append(body)
        count = len(type(self).requests)
        if type(self).mode == "redirect":
            self.send_response(type(self).redirect_status)
            self.send_header("Location", "/redirected")
            self.end_headers()
            return
        if type(self).mode == "malformed" and count == 1:
            response = self._response({"id": "bad-1", "name": "search_nodes", "arguments": "{broken"}, None)
        elif count == 1:
            response = self._response({"id": "call-1", "name": "search_nodes", "arguments": '{"q":"E2"}'}, None)
        else:
            ids = []
            for message in body["messages"]:
                if message["role"] == "tool":
                    data = json.loads(message["content"])
                    ids = [row["id"] for row in data.get("result", []) if isinstance(row, dict) and "id" in row]
            response = self._response(None, f"根拠は [{ids[0]}] です。" if ids else "記録が見つかりません。")
        payload = json.dumps(response).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _response(self, call, content):
        message = {"role": "assistant", "content": content, "tool_calls": []}
        if call:
            message["tool_calls"] = [{"id": call["id"], "type": "function", "function": {
                "name": call["name"], "arguments": call["arguments"]}}]
            message["content"] = None
        return {"id": "stub", "object": "chat.completion", "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls" if call else "stop"}]}

    def log_message(self, *_args):
        pass


class OpenAILLMCase(SeededCase):
    def run_agent(self, url, question, history=None, extra_env=None):
        environment = os.environ.copy()
        environment.update({"LABGRAPH_DB": self.db, "LLM_MODE": "openai", "LLM_BASE_URL": url, "LLM_MODEL": "stub"})
        if extra_env:
            environment.update(extra_env)
        payload = {"question": question}
        if history is not None:
            payload["history"] = history
        return subprocess.run(
            [sys.executable, str(ROOT / "labgraph.py"), "ask", "--user", "suzuki", "--workflow", "explain_decision"],
            input=json.dumps(payload, ensure_ascii=False), capture_output=True, text=True, env=environment, timeout=30,
        )

    def server(self, mode):
        StubHandler.requests = []
        StubHandler.redirected_requests = 0
        StubHandler.redirect_status = 307
        StubHandler.mode = mode
        server = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, f"http://127.0.0.1:{server.server_address[1]}/v1"

    def test_openai_tools_history_and_proxy_bypass(self):
        server, url = self.server("normal")
        try:
            result = self.run_agent(url, "E2で複数温度にしたのはなぜ?", extra_env={"HTTP_PROXY": "http://127.0.0.1:1", "HTTPS_PROXY": "http://127.0.0.1:1"})
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            first = json.loads(result.stdout)
            self.assertTrue(first["citations"])
            self.assertGreaterEqual(len(StubHandler.requests), 2)
            second_messages = StubHandler.requests[1]["messages"]
            assistant = next(m for m in second_messages if m["role"] == "assistant")
            tool = next(m for m in second_messages if m["role"] == "tool")
            self.assertEqual(assistant["tool_calls"][0]["id"], tool["tool_call_id"])
            history_result = self.run_agent(url, "E1はどの仮説を検証する実験?", first["history"])
            self.assertEqual(history_result.returncode, 0, history_result.stderr + history_result.stdout)
            self.assertTrue(json.loads(history_result.stdout)["citations"])
        finally:
            server.shutdown()

    def test_malformed_arguments_are_normalized(self):
        server, url = self.server("malformed")
        try:
            result = self.run_agent(url, "E2")
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertGreaterEqual(len(StubHandler.requests), 2)
            assistant = next(m for m in StubHandler.requests[1]["messages"] if m["role"] == "assistant")
            json.loads(assistant["tool_calls"][0]["function"]["arguments"])
        finally:
            server.shutdown()

    def test_redirect_is_not_followed(self):
        for status in (302, 307):
            server, url = self.server("redirect")
            StubHandler.redirect_status = status
            try:
                result = self.run_agent(url, "E2")
                self.assertEqual(result.returncode, 1)
                self.assertEqual(StubHandler.redirected_requests, 0)
            finally:
                server.shutdown()

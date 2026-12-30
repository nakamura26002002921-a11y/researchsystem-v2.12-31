# features/llm.py
# ============================================================
# Usage:
# ============================================================

"""LLM への接続。どちらも complete(messages, tools) -> {"content": str|None, "tool_calls": [...]}。

- OpenAILLM : OpenAI 互換 API(vLLM 等)。接続先は loopback / プライベートアドレスだけ許可。
- MockLLM   : GPU なしでテスト・デモするための台本型(決定的)。
tool_calls の各要素は {"id": str, "name": str, "arguments": "<JSON文字列>"}。
"""
import ipaddress
import json
import re
import socket
import threading
import time
from urllib.parse import urlparse

from lib.config import env

_last_llm_call = None
_interval_lock = threading.Lock()


def external_llm_error() -> str | None:
    """外部LLMの利用条件に違反していれば、利用者向けの拒否理由を返す。"""
    if not is_external_llm():
        return None
    if env("LABGRAPH_ALLOW_EXTERNAL_LLM") != "fictional-data-only":
        return ("外部LLMへの送信を拒否しました。利用する場合は "
                "LABGRAPH_ALLOW_EXTERNAL_LLM=fictional-data-only を設定してください。"
                "送られるのは質問と、ツールが返した記録の本文です。"
                "実データや非公開データは使わないでください。")
    if env("LABGRAPH_AGENT_MAX_SENSITIVITY", "internal") == "restricted":
        return ("外部LLMと LABGRAPH_AGENT_MAX_SENSITIVITY=restricted の組み合わせを拒否しました。"
                "restricted の記録を外部へ送ることはできません。")
    return None


def is_external_llm() -> bool:
    """明示した egress 中継経由の OpenRouter 接続かを判定する。"""
    if env("LLM_MODE", "mock") != "openai":
        return False
    url = urlparse(env("LLM_BASE_URL", "http://127.0.0.1:8000/v1"))
    return url.hostname == "llm-egress"


def assert_private_url(url: str) -> None:
    """接続先の名前解決結果がすべて loopback / プライベートでなければ拒否する(データを外に出さない)。"""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError(f"LLM_BASE_URL が不正です: {url}")
    try:
        infos = socket.getaddrinfo(parsed.hostname, parsed.port or 80, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise ValueError(f"LLM の接続先のホスト名を解決できません({parsed.hostname})。LLM_BASE_URL を確認してください")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not (ip.is_loopback or ip.is_private):
            raise ValueError(f"LLM の接続先が外部アドレスです({ip})。ローカルかプライベートのみ許可します")


class OpenAILLM:
    def __init__(self, base_url: str, model: str, api_key: str | None = None):
        assert_private_url(base_url)
        import httpx
        import openai

        # trust_env=False: 環境変数のプロキシを使わない / リダイレクトを追わない
        http = httpx.Client(trust_env=False, follow_redirects=False, timeout=120)
        self.client = openai.OpenAI(base_url=base_url, api_key=api_key or "none", http_client=http, max_retries=0)
        self.model = model
        self.min_interval = max(0.0, float(env("LLM_MIN_INTERVAL", "0") or 0))
        self.last_call = None

    def close(self) -> None:
        self.client.close()

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        self._wait_for_interval()
        resp = self.client.chat.completions.create(
            model=self.model, messages=messages, temperature=0,
            tools=[{"type": "function", "function": t} for t in tools] or None)
        msg = resp.choices[0].message
        calls = [{"id": c.id, "name": c.function.name, "arguments": c.function.arguments} for c in msg.tool_calls or []]
        result = {"content": msg.content, "tool_calls": calls}
        usage = getattr(resp, "usage", None)
        if usage is not None:
            if hasattr(usage, "model_dump"):
                usage = usage.model_dump()
            elif hasattr(usage, "dict"):
                usage = usage.dict()
            result["usage"] = usage
        return result

    def _wait_for_interval(self) -> None:
        global _last_llm_call
        with _interval_lock:
            current = time.monotonic()
            if _last_llm_call is not None:
                remaining = self.min_interval - (current - _last_llm_call)
                if remaining > 0:
                    time.sleep(remaining)
            _last_llm_call = time.monotonic()


_WORDS = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff\u30a0-\u30ff]+")


def keywords(question: str) -> str:
    return " ".join(w for w in _WORDS.findall(question) if len(w) >= 2)


def _tool_results(messages: list[dict]) -> list[dict]:
    """直近のユーザー発言以降のツール結果(JSON)を古い順に返す。"""
    last_user = max(i for i, m in enumerate(messages) if m["role"] == "user")
    return [json.loads(m["content"]) for m in messages[last_user + 1:] if m["role"] == "tool"]


class MockLLM:
    """検索 → 来歴をたどる →(提案ツールがあれば提案)→ 引用付きで回答、を決定的に再現する。"""

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        question = [m for m in messages if m["role"] == "user"][-1]["content"]
        results = _tool_results(messages)
        names = {t["name"] for t in tools}

        def call(name, **args):
            arguments = json.dumps(args, ensure_ascii=False)
            tool_call = {"id": f"mock-{len(results)}", "name": name, "arguments": arguments}
            return {"content": None, "tool_calls": [tool_call]}

        def say(text):
            return {"content": text, "tool_calls": []}

        n = len(results)
        if n == 0:
            q = keywords(question)
            return call("search_nodes", q=q) if q else say("記録が見つかりません。")
        if any("error" in r for r in results):
            return say("記録の取得中にエラーがありました。もう一度お試しください。")
        if n == 1:
            hits = results[0]["result"]
            if not hits:
                return say("記録が見つかりません。")
            if "存在しないID" in question:  # A4 用: 引用検証が働くことの確認
                return say(f"根拠は [{hits[0]['id']}] と [N-FFFFFF] です。")
            target = next((h for h in hits if h["type"] in ("experiment", "decision")), hits[0])
            return call("trace_provenance", id=target["id"], direction="why", depth=4)
        nodes = results[1]["result"]["nodes"]
        decision = next((x for x in nodes if x["type"] == "decision"), None)
        if n == 2 and "propose_node" in names and decision:
            return call("propose_node", type="experiment", title="次の実験案(モック): 追加の反復",
                        body="根拠となる決定に従い、反復数を増やして再検証する案(モック生成)。",
                        links=[{"type": "follows", "to": decision["id"]}])
        lines = [f"- {x['title']} [{x['id']}]" for x in nodes]
        extra = ""
        if n >= 3 and "error" not in results[2] and results[2]["result"].get("id"):
            extra = f"\n次の実験案を提案として作成しました({results[2]['result']['id']})。承認すると記録に反映されます。"
        return say("記録をたどった結果です。\n" + "\n".join(lines) + extra)


def assistant_message(reply: dict) -> dict:
    """LLM の返答を履歴に残す形にする。壊れた引数 JSON は "{}" にする。"""
    message = {"role": "assistant", "content": reply["content"]}
    if reply["tool_calls"]:
        message["tool_calls"] = [
            {"id": c["id"], "type": "function",
             "function": {"name": c["name"], "arguments": _normalize_arguments(c["arguments"])}}
            for c in reply["tool_calls"]]
    return message


def _normalize_arguments(text) -> str:
    try:
        parsed = json.loads(text or "{}")
    except (TypeError, ValueError):
        return "{}"
    return json.dumps(parsed, ensure_ascii=False) if isinstance(parsed, dict) else "{}"


def make_llm():
    mode = env("LLM_MODE", "mock")
    if mode == "mock":
        return MockLLM()
    if mode == "openai":
        url = env("LLM_BASE_URL", "http://127.0.0.1:8000/v1")
        return OpenAILLM(url, env("LLM_MODEL", "local-model"), env("LLM_API_KEY"))
    raise ValueError(f"LLM_MODE が不正です: {mode}")

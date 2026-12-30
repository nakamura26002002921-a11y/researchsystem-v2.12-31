# tests/test_openrouter.py
# ============================================================
# Usage:
# ============================================================

import re
from pathlib import Path
from unittest.mock import patch

import features.llm
from features.llm import OpenAILLM


ROOT = Path(__file__).resolve().parents[1]


def test_openrouter_egress_is_profiled_and_not_published():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    service = re.search(r"\n  llm-egress:\n(.*?)(?=\n  [a-z]|\Z)", compose, re.S).group(1)
    assert "profiles: [openrouter]" in service
    assert "networks: [internal, external]" in service
    assert "ports:" not in service
    assert "LLM_MIN_INTERVAL: ${LLM_MIN_INTERVAL:-0}" in compose


def test_egress_only_proxies_openrouter_chat_completions():
    config = (ROOT / "deploy/llm-egress/nginx.conf").read_text(encoding="utf-8")
    assert "location = /api/v1/chat/completions" in config
    assert "if ($request_method != POST) { return 405; }" in config
    assert "proxy_pass https://openrouter.ai/api/v1/chat/completions" in config
    assert "proxy_ssl_verify on" in config
    assert "proxy_ssl_server_name on" in config
    assert "proxy_ssl_name openrouter.ai" in config
    assert "proxy_set_header Host openrouter.ai" in config
    assert "access_log off" in config
    assert "proxy_read_timeout 130s" in config


def test_llm_min_interval_waits_between_calls():
    llm = OpenAILLM.__new__(OpenAILLM)
    llm.min_interval = 3.5
    with patch.object(features.llm, "_last_llm_call", 10.0):
        with patch("features.llm.time.monotonic", side_effect=[11.0, 11.1]) as clock:
            with patch("features.llm.time.sleep") as sleep:
                llm._wait_for_interval()
    sleep.assert_called_once_with(2.5)
    assert clock.call_count == 2


def test_llm_min_interval_is_shared_between_instances():
    first, second = OpenAILLM.__new__(OpenAILLM), OpenAILLM.__new__(OpenAILLM)
    first.min_interval = second.min_interval = 1.0
    with patch.object(features.llm, "_last_llm_call", None):
        with patch("features.llm.time.monotonic", side_effect=[10.0, 10.1, 10.2, 10.3]):
            with patch("features.llm.time.sleep") as sleep:
                first._wait_for_interval()
                second._wait_for_interval()
    assert sleep.call_count == 1
    assert abs(sleep.call_args.args[0] - 0.9) < 1e-9

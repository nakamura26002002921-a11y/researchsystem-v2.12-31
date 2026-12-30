# tests/test_external_llm.py
# ============================================================
# Usage:
# ============================================================

"""外部LLMのオプトイン、機密度拒否、画面表示をネットワークなしで確認する。"""
import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.base import PASSWORDS, SeededCase


class ExternalPolicy(unittest.TestCase):
    def test_external_detection_is_specific_to_egress_host(self):
        from features.llm import is_external_llm

        with patch.dict(os.environ, {"LLM_MODE": "openai", "LLM_BASE_URL": "http://llm-egress:8080/api/v1"}):
            self.assertTrue(is_external_llm())
        with patch.dict(os.environ, {"LLM_MODE": "openai", "LLM_BASE_URL": "http://llm:8000/v1"}):
            self.assertFalse(is_external_llm())
        with patch.dict(os.environ, {"LLM_MODE": "mock", "LLM_BASE_URL": "http://llm-egress:8080/api/v1"}):
            self.assertFalse(is_external_llm())

    def test_external_llm_requires_opt_in_and_rejects_restricted(self):
        from features.agent import ask
        from features.llm import external_llm_error

        values = {"LLM_MODE": "openai", "LLM_BASE_URL": "http://llm-egress:8080/api/v1"}
        with patch.dict(os.environ, values, clear=False):
            os.environ.pop("LABGRAPH_ALLOW_EXTERNAL_LLM", None)
            result = ask("sato", "explain_decision", "質問")
            self.assertEqual(result["status"], 403)
            self.assertIn("LABGRAPH_ALLOW_EXTERNAL_LLM=fictional-data-only", result["error"])
            self.assertIn("質問と、ツールが返した記録の本文", result["error"])
        values["LABGRAPH_ALLOW_EXTERNAL_LLM"] = "fictional-data-only"
        values["LABGRAPH_AGENT_MAX_SENSITIVITY"] = "restricted"
        with patch.dict(os.environ, values, clear=False):
            self.assertIn("restricted", external_llm_error())


class ExternalStartup(unittest.TestCase):
    def test_startup_rejects_without_opt_in(self):
        import lib.config
        from features.web_startup import check_startup

        values = {**PASSWORDS, "LLM_MODE": "openai", "LLM_BASE_URL": "http://llm-egress:8080/api/v1"}
        with tempfile.TemporaryDirectory() as tmp, patch.object(lib.config, "ROOT", Path(tmp)), \
                patch.dict(os.environ, values, clear=False), patch("features.web_startup.assert_private_url"), \
                self.assertRaises(SystemExit) as raised:
            check_startup()
        self.assertIn("LABGRAPH_ALLOW_EXTERNAL_LLM=fictional-data-only", str(raised.exception))

    def test_startup_warns_only_after_opt_in(self):
        import lib.config
        from features.web_startup import check_startup

        values = {**PASSWORDS, "LLM_MODE": "openai", "LLM_BASE_URL": "http://llm-egress:8080/api/v1",
                  "LABGRAPH_ALLOW_EXTERNAL_LLM": "fictional-data-only"}
        with tempfile.TemporaryDirectory() as tmp, patch.object(lib.config, "ROOT", Path(tmp)), \
                patch.dict(os.environ, values, clear=False), patch("features.web_startup.assert_private_url"):
            output = io.StringIO()
            with contextlib.redirect_stderr(output):
                check_startup()
        self.assertIn("外部LLM(架空データ専用)", output.getvalue())


class ExternalDisplay(SeededCase):
    def test_api_me_reports_external_without_changing_llm_mode(self):
        from fastapi.testclient import TestClient
        from features.web import app

        values = {"LLM_MODE": "openai", "LLM_BASE_URL": "http://llm-egress:8080/api/v1"}
        with patch.dict(os.environ, values, clear=False):
            client = TestClient(app, base_url="http://127.0.0.1:8000")
            response = client.post("/api/login", json={"name": "sato", "password": "pw-sato"})
            self.assertEqual(response.status_code, 200, response.text)
            data = client.get("/api/me").json()
        self.assertEqual(data["llm_mode"], "openai")
        self.assertTrue(data["llm_external"])

    def test_mock_and_local_llm_are_not_external(self):
        from features.llm import is_external_llm

        with patch.dict(os.environ, {"LLM_MODE": "mock"}, clear=False):
            self.assertFalse(is_external_llm())
        with patch.dict(os.environ, {"LLM_MODE": "openai", "LLM_BASE_URL": "http://llm:8000/v1"}, clear=False):
            self.assertFalse(is_external_llm())

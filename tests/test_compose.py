# tests/test_compose.py
# ============================================================
# Usage:
# ============================================================

import re
import os
import shutil
import subprocess
import unittest
from pathlib import Path


class ComposeConfigCase(unittest.TestCase):
    def test_citation_hint_has_an_explicit_off_default(self):
        compose = (Path(__file__).resolve().parents[1] / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("LABGRAPH_AGENT_CITE_HINT: ${LABGRAPH_AGENT_CITE_HINT:-off}", compose)

    def test_llm_profile_has_safe_defaults(self):
        compose = (Path(__file__).resolve().parents[1] / "docker-compose.yml").read_text(encoding="utf-8")
        llm = re.search(r"\n  llm:\n(.*?)(?=\n  [a-z]|\Z)", compose, re.S)
        self.assertIsNotNone(llm)
        self.assertNotIn(":?", llm.group(1))
        self.assertIn("VLLM_IMAGE_TAG:-CONFIGURE_VLLM_TAG", llm.group(1))
        self.assertIn("LLM_MODEL_DIR:-CONFIGURE_MODEL_DIR", llm.group(1))

    @unittest.skipUnless(shutil.which("docker"), "docker がありません")
    def test_config_succeeds_without_ollama_image_tag(self):
        root = Path(__file__).resolve().parents[1]
        child_env = os.environ.copy()
        child_env.pop("OLLAMA_IMAGE_TAG", None)
        for user in ("SATO", "SUZUKI", "TANAKA"):
            child_env[f"LABGRAPH_INITIAL_PASSWORD_{user}"] = "compose-test-password"
        result = subprocess.run(
            ["docker", "compose", "config", "-q"], cwd=root, env=child_env,
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


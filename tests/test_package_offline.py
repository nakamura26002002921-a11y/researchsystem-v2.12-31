# tests/test_package_offline.py
# ============================================================
# Usage:
# ============================================================

import os
import shutil
import stat
import subprocess
from pathlib import Path

from tests.base import ROOT


def test_package_offline_uses_docker_build_and_copies_verify_files(tmp_path):
    repo = tmp_path / "repo"
    shutil.copytree(ROOT, repo, ignore=shutil.ignore_patterns(".git", ".venv", ".env", "data"))
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_docker = fake_bin / "docker"
    fake_docker.write_text(
        """#!/bin/sh
set -eu
printf '%s\\n' "$*" >> "$FAKE_DOCKER_LOG"
if [ "${1:-}" = compose ]; then
  echo 'compose command is forbidden in this test' >&2
  exit 99
fi
if [ "${1:-}" = save ]; then
  shift
  while [ "$1" != -o ]; do shift; done
  shift
  : > "$1"
fi
""",
        encoding="utf-8",
    )
    fake_docker.chmod(fake_docker.stat().st_mode | stat.S_IXUSR)
    output = tmp_path / "offline-package"
    environment = os.environ.copy()
    environment["PATH"] = f"{fake_bin}:{environment['PATH']}"
    environment["FAKE_DOCKER_LOG"] = str(tmp_path / "docker.log")
    result = subprocess.run(
        ["sh", "deploy/package_offline.sh", str(output)], cwd=repo,
        capture_output=True, text=True, env=environment,
    )
    assert result.returncode == 0, result.stderr
    log = (tmp_path / "docker.log").read_text(encoding="utf-8")
    assert "compose build" not in log
    assert "build -t labgraph-app:poc ." in log
    assert "save -o " + str(output / "labgraph-app.tar") in log
    assert (output / "docs/VERIFY.md").is_file()
    assert (output / "deploy/check_egress.sh").is_file()

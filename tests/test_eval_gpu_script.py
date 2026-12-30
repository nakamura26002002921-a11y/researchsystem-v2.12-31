# tests/test_eval_gpu_script.py
# ============================================================
# Usage:
# ============================================================

import os
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_gpu_script_has_safe_preflight_and_cleanup():
    script = (ROOT / "deploy/eval_gpu.sh").read_text(encoding="utf-8")
    assert "nvidia-smi --query-gpu=memory.free" in script
    assert "nvidia-smi --query-compute-apps" in script
    assert "trap" in script
    assert "docker compose stop ollama" in script
    assert "docker compose up -d app" in script
    assert "deploy/smoke.py" in script
    assert "docker compose down" not in script
    assert "-v" not in script
    assert "LABGRAPH_INITIAL_PASSWORD" not in script


def _write_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(0o755)


def _script_copy(tmp_path: Path) -> Path:
    deploy = tmp_path / "deploy"
    deploy.mkdir()
    target = deploy / "eval_gpu.sh"
    shutil.copy2(ROOT / "deploy/eval_gpu.sh", target)
    return target


def _fake_tools(tmp_path: Path, *, fail_first_eval=False, fail_ollama_once=False):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "commands.log"
    state = tmp_path / "state"
    state.mkdir()
    _write_executable(
        bin_dir / "jq",
        """#!/bin/sh
if [ "$1" = "--help" ]; then
  exit 0
fi
printf '0.5\\t0\\t2/2\\t0\\t0\\t0\\t0\\t0\\n'
""",
    )
    _write_executable(
        bin_dir / "git",
        """#!/bin/sh
case "$1 $2" in
  'status --porcelain') exit 0 ;;
  'rev-parse --short') echo fake123 ;;
esac
exit 0
""",
    )
    _write_executable(
        bin_dir / "nvidia-smi",
        """#!/bin/sh
case "$*" in
  *query-compute-apps*) exit 0 ;;
  *) echo '7000 MiB' ;;
esac
""",
    )
    fail_eval = "1" if fail_first_eval else "0"
    fail_ollama = "1" if fail_ollama_once else "0"
    _write_executable(
        bin_dir / "docker",
        f"""#!/bin/sh
printf 'CITE=%s PREFETCH=%s %s\\n' \"$LABGRAPH_AGENT_CITE_HINT\" \"$LABGRAPH_AGENT_PREFETCH\" \"$*\" >> \"{log}\"
if [ \"$1\" != \"compose\" ]; then exit 0; fi
shift
if [ \"$1\" = \"exec\" ] && [ \"$3\" = \"ollama\" ]; then
  if [ \"{fail_ollama}\" = \"1\" ] && [ ! -f \"{state}/ollama.failed\" ]; then
    touch \"{state}/ollama.failed\"
    exit 1
  fi
  echo 'qwen2.5:7b 4.7 GB'
  exit 0
fi
if [ \"$1\" = \"exec\" ] && [ \"$3\" = \"app\" ]; then
  case \"$*\" in
    *'python -c'*) exit 0 ;;
    *'python labgraph.py eval'*)
      if [ \"{fail_eval}\" = \"1\" ] && [ ! -f \"{state}/eval.failed\" ]; then
        touch \"{state}/eval.failed\"
        exit 1
      fi
      exit 0
      ;;
    *'python deploy/smoke.py'*) exit 0 ;;
  esac
fi
if [ \"$1\" = \"cp\" ]; then
  destination=\"$3\"
  printf '{{\"summary\":{{\"errors\":0}}}}\\n' > \"$destination\"
fi
exit 0
""",
    )
    return bin_dir, log


def _run_script(script: Path, bin_dir: Path, tmp_path: Path, args=None) -> subprocess.CompletedProcess:
    environment = os.environ.copy()
    environment["PATH"] = f"{bin_dir}:{environment['PATH']}"
    return subprocess.run(
        ["sh", str(script), *(args or [])], cwd=tmp_path, env=environment,
        text=True, capture_output=True, check=False,
    )


def test_gpu_script_runs_all_conditions_and_cleans_up_after_eval_error(tmp_path):
    script = _script_copy(tmp_path)
    bin_dir, log = _fake_tools(tmp_path, fail_first_eval=True)

    result = _run_script(script, bin_dir, tmp_path)

    commands = log.read_text(encoding="utf-8").splitlines()
    assert result.returncode != 0
    assert sum("python labgraph.py eval" in command for command in commands) == 8
    assert any("stop ollama" in command for command in commands)
    assert any("python deploy/smoke.py" in command for command in commands)
    assert "失敗(結果なし)" in result.stdout


def test_gpu_script_does_not_overwrite_existing_result(tmp_path):
    script = _script_copy(tmp_path)
    bin_dir, log = _fake_tools(tmp_path)
    result_file = tmp_path / "trace-eval-off-standard.json"
    result_file.write_text("old", encoding="utf-8")

    result = _run_script(script, bin_dir, tmp_path)

    assert result.returncode != 0
    assert result_file.read_text(encoding="utf-8") == "old"
    assert not log.exists()


def test_gpu_script_cite_compare_passes_options_and_uses_cite_filename(tmp_path):
    script = _script_copy(tmp_path)
    bin_dir, log = _fake_tools(tmp_path)

    result = _run_script(script, bin_dir, tmp_path, ["--compare", "cite", "--sets", "fresh2"])

    commands = log.read_text(encoding="utf-8").splitlines()
    assert result.returncode == 0
    assert (tmp_path / "trace-eval-cite-off-fresh2.json").exists()
    assert (tmp_path / "trace-eval-cite-on-fresh2.json").exists()
    assert any("CITE=off PREFETCH=off" in command and "--build app" in command for command in commands)
    assert any("CITE=on PREFETCH=off" in command and "--build app" in command for command in commands)
    assert (tmp_path / "data/smoke-last.txt").exists()


def test_gpu_script_waits_through_one_ollama_failure(tmp_path):
    script = _script_copy(tmp_path)
    bin_dir, log = _fake_tools(tmp_path, fail_ollama_once=True)

    result = _run_script(script, bin_dir, tmp_path)

    commands = log.read_text(encoding="utf-8").splitlines()
    assert result.returncode == 0
    assert sum("ollama list" in command for command in commands) == 2


def test_gpu_script_does_not_start_docker_without_jq(tmp_path):
    script = _script_copy(tmp_path)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "commands.log"
    _write_executable(bin_dir / "docker", f"#!/bin/sh\nprintf 'called\\n' >> '{log}'\n")

    result = _run_script(script, bin_dir, tmp_path)

    assert result.returncode != 0
    assert not log.exists()


def test_gpu_script_does_not_start_docker_with_dirty_tree(tmp_path):
    script = _script_copy(tmp_path)
    bin_dir, log = _fake_tools(tmp_path)
    _write_executable(
        bin_dir / "git",
        """#!/bin/sh
if [ "$1 $2" = "status --porcelain" ]; then
  echo ' M changed'
fi
""",
    )

    result = _run_script(script, bin_dir, tmp_path)

    assert result.returncode != 0
    assert not log.exists()

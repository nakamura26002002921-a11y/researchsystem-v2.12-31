# lib/config.py
# ============================================================
# Usage:
# ============================================================

"""設定の読み込み(.env と環境変数)と、型定義(schema.yaml)・ワークフローの読み込み。"""
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SENSITIVITIES = ("public", "internal", "restricted")  # 左ほど緩い
VISIBILITIES = ("private", "project", "lab")
CHANNELS = ("web", "agent", "mcp", "cli", "import")
SEED_USERS = ("sato", "suzuki", "tanaka")


def db_path() -> Path:
    return Path(env("LABGRAPH_DB", str(ROOT / "data" / "labgraph.db")))


def channel_cap(channel: str) -> str:
    """チャネルごとの sensitivity 上限。agent / mcp は既定 internal(外部LLM経由の漏洩対策)。"""
    if channel in ("agent", "mcp"):
        cap = env(f"LABGRAPH_{channel.upper()}_MAX_SENSITIVITY", "internal")
        if cap not in SENSITIVITIES:
            raise ValueError(f"LABGRAPH_{channel.upper()}_MAX_SENSITIVITY が不正です: {cap}")
        return cap
    return "restricted"


def load_schema() -> dict:
    data = yaml.safe_load((config_dir() / "schema.yaml").read_text(encoding="utf-8"))
    nodes = set(data["node_types"])
    for name, rule in data["edge_types"].items():
        for end in ("src", "dst"):
            for t in rule[end]:
                if t != "*" and t not in nodes:
                    raise ValueError(f"schema.yaml: {name}.{end} に未定義の型 {t}")
    return data


def edge_allowed(schema: dict, edge_type: str, src_type: str, dst_type: str) -> bool:
    rule = schema["edge_types"].get(edge_type)
    if rule is None:
        return False
    ok = lambda allowed, t: "*" in allowed or t in allowed  # noqa: E731
    return ok(rule["src"], src_type) and ok(rule["dst"], dst_type)


def load_workflows() -> dict[str, dict]:
    flows = {}
    for path in sorted((config_dir() / "workflows").glob("*.yaml")):
        wf = yaml.safe_load(path.read_text(encoding="utf-8"))
        if wf["name"] != path.stem:
            raise ValueError(f"{path.name}: name はファイル名と一致させてください")
        flows[wf["name"]] = wf
    return flows


def config_dir() -> Path:
    """型・ワークフローの置き場所。LABGRAPH_CONFIG_DIR で切り替えられる(A5 の検証用)。"""
    return Path(env("LABGRAPH_CONFIG_DIR", str(ROOT / "config")))


def env(name: str, default: str | None = None) -> str | None:
    """環境変数 > .env > 既定値の順。.env は ROOT/.env を読む。"""
    if name in os.environ:
        return os.environ[name]
    dotenv = ROOT / ".env"
    if dotenv.is_file():
        for line in dotenv.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                if key.strip() == name:
                    return value.strip().strip("'\"")
    return default

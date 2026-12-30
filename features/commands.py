# features/commands.py
# ============================================================
# Usage:
# ============================================================

"""データ操作コマンドの一覧と、その実行。CLI・Web・AI・MCP はすべて execute() を通る。

コマンドを増やすとき: COMMANDS に1項目足す(引数の定義と、lib/ の関数の呼び出し)。
権限の判定と SQL はここに書かない(lib/ だけ)。
"""
import json
import sys
from typing import Callable, NamedTuple

from lib import discussions, graph, importer, nodes, proposals, tasks
from lib.access import LGError, make_actor
from lib.config import db_path
from lib.db import audit, connect

REQUIRED = object()


class Command(NamedTuple):
    help: str
    params: dict  # {引数名: (型, 既定値)}  型は str / int / bool / "json"
    run: Callable  # (conn, actor, p) -> 結果


def _create_node(conn, actor, p):
    if "import_key" in p["attrs"]:
        raise LGError("import_key は取り込み専用です")
    return nodes.create_node(conn, actor, **p)


def _update_node(conn, actor, p):
    node_id = p.pop("id")
    return nodes.update_node(conn, actor, node_id, **p)


def _log_llm_send(conn, actor, p):
    audit(conn, actor, "llm_send")  # 本文は記録しない
    return {"logged": True}


ID = {"id": (str, REQUIRED)}

COMMANDS = {
    "search": Command(
        "キーワード検索(空白区切りOR)",
        {"q": (str, REQUIRED), "type": (str, None), "project_id": (int, None), "limit": (int, 20)},
        lambda c, a, p: nodes.search(c, a, p["q"], type=p["type"], project_id=p["project_id"], limit=p["limit"])),
    "get_node": Command(
        "記録を1件取得", ID,
        lambda c, a, p: nodes.get_node(c, a, p["id"])),
    "create_node": Command(
        "記録を作る",
        {"type": (str, REQUIRED), "title": (str, REQUIRED), "body": (str, ""), "project_id": (int, None),
         "visibility": (str, "private"), "sensitivity": (str, "internal"), "attrs": ("json", {})},
        _create_node),
    "update_node": Command(
        "記録を編集(owner のみ・version 一致が必要)",
        {"id": (str, REQUIRED), "version": (int, REQUIRED), "title": (str, None), "body": (str, None),
         "visibility": (str, None), "sensitivity": (str, None), "attrs": ("json", None), "reason": (str, "")},
        _update_node),
    "visible": Command(
        "渡した ID のうち見えるものだけ返す", {"ids": ("json", REQUIRED)},
        lambda c, a, p: {"visible": nodes.visible_ids(c, a, p["ids"])}),
    "projects": Command(
        "所属プロジェクトの一覧", {},
        lambda c, a, p: nodes.list_projects(c, a)),
    "set_task_state": Command(
        "タスクの状態を変更する(担当者またはownerのみ)",
        {"id": (str, REQUIRED), "version": (int, REQUIRED), "state": (str, REQUIRED)},
        lambda c, a, p: tasks.set_state(c, a, p["id"], p["version"], p["state"])),
    "tasks": Command(
        "自分のタスク一覧", {"state": (str, None)},
        lambda c, a, p: tasks.list_tasks(c, a, p["state"])),
    "discuss": Command(
        "記録に議論を付ける", {"target": (str, REQUIRED), "title": (str, REQUIRED), "body": (str, ""),
                              "visibility": (str, None), "sensitivity": (str, None)},
        lambda c, a, p: discussions.discuss(c, a, p["target"], p["title"], p["body"],
                                            p["visibility"], p["sensitivity"])),
    "discussions": Command(
        "記録に付いた議論の一覧", {"target": (str, REQUIRED)},
        lambda c, a, p: discussions.list_discussions(c, a, p["target"])),
    "add_edge": Command(
        "エッジを追加(src の owner のみ)",
        {"src": (str, REQUIRED), "type": (str, REQUIRED), "dst": (str, REQUIRED), "note": (str, "")},
        lambda c, a, p: graph.add_edge(c, a, p["src"], p["type"], p["dst"], p["note"])),
    "neighbors": Command(
        "直接つながる記録", ID,
        lambda c, a, p: graph.neighbors(c, a, p["id"])),
    "trace": Command(
        "来歴をたどる(why=根拠 / impact=影響 / both)",
        {"id": (str, REQUIRED), "direction": (str, "why"), "depth": (int, 4)},
        lambda c, a, p: graph.trace(c, a, p["id"], p["direction"], p["depth"])),
    "propose": Command(
        "提案を作る(承認まで反映されない)", {"payload": ("json", REQUIRED), "sources": ("json", [])},
        lambda c, a, p: proposals.create_proposal(c, a, p["payload"], p["sources"])),
    "proposals": Command(
        "自分の提案の一覧", {"status": (str, None)},
        lambda c, a, p: proposals.list_proposals(c, a, p["status"])),
    "decide": Command(
        "提案を承認/却下(依頼者本人のみ)", {"id": (str, REQUIRED), "approve": (bool, REQUIRED)},
        lambda c, a, p: proposals.decide_proposal(c, a, p["id"], p["approve"])),
    "import_md": Command(
        "ディレクトリの Markdown を取り込む", {"dir": (str, REQUIRED)},
        lambda c, a, p: importer.import_dir(c, a, p["dir"])),
    "log_llm_send": Command("LLM 送信を監査ログに残す", {}, _log_llm_send),
}


def is_error(result) -> bool:
    return isinstance(result, dict) and "error" in result


def execute(name: str, user: str, params=None, *, flags: dict | None = None,
            channel: str = "cli", db=None):
    """コマンドを1つ実行する。1回=1トランザクション。
    例外は外に出さず、失敗は {"error": 日本語, "status": HTTP相当} を返す。"""
    conn = None
    try:
        command = COMMANDS[name]
        values = _build_params(command.params, params, flags or {})
        conn = connect(db or db_path())
        actor = make_actor(conn, user, channel)
        result = command.run(conn, actor, values)
        conn.commit()
        return result
    except LGError as exc:
        if conn:
            conn.rollback()
        return {"error": str(exc), "status": exc.code}
    except Exception as exc:  # 想定外。詳細は stderr、利用者には一般的な文言だけ返す
        if conn:
            conn.rollback()
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return {"error": "内部エラーが発生しました", "status": 500}
    finally:
        if conn:
            conn.close()


def _build_params(spec: dict, params, flags: dict) -> dict:
    """CLI の文字列フラグ → 型変換 → params(dict か JSON 文字列)で上書き → 既定値を補う。
    定義していない引数は捨てる。"""
    try:
        values = {name: _cast(spec[name][0], text) for name, text in flags.items()}
        parsed = json.loads(params) if isinstance(params, str) else params
        if parsed is not None:
            if not isinstance(parsed, dict):
                raise ValueError("params must be an object")
            values.update(parsed)
        for name, (kind, default) in spec.items():
            if name not in values:
                if default is REQUIRED:
                    raise LGError(f"--{name} は必須です")
                values[name] = default
            value = values[name]
            if value is None and default is None:
                continue
            if kind is str and not isinstance(value, str):
                raise ValueError(name)
            if kind is int and (not isinstance(value, int) or isinstance(value, bool)):
                raise ValueError(name)
            if kind is bool and not isinstance(value, bool):
                raise ValueError(name)
        return {name: values[name] for name in spec}
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        raise LGError("引数の形式または型が不正です", 400) from exc


def _cast(kind, text: str):
    if kind is int:
        return int(text)
    if kind == "json":
        return json.loads(text)
    if kind is bool:
        lowered = text.lower()
        if lowered not in ("0", "1", "true", "false", "yes", "no"):
            raise ValueError(text)
        return lowered in ("1", "true", "yes")
    return text

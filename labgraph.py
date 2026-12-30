#!/usr/bin/env python3
# labgraph.py
# ============================================================
# Usage:
# ============================================================

"""LabGraph の入口はこのファイルだけ。コードを読むときはここから。

    python3 labgraph.py --help                     コマンド一覧
    python3 labgraph.py <コマンド> --help          引数
    python3 labgraph.py search --user sato --q E2  実行例

コマンドは2種類。
  データ操作 : features/commands.py の表にある。結果は JSON 1つ。
  アプリ機能 : このファイルの run_xxx → features/xxx.py
"""


import argparse
import json
import sys

from features.commands import COMMANDS, execute, is_error


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.handler(args)


# ---------- 引数の定義 ----------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="LabGraph: 研究室の知識グラフ")
    sub = parser.add_subparsers(dest="command", required=True, metavar="コマンド")

    def add(name, handler, help_text):
        p = sub.add_parser(name, help=help_text, description=help_text)
        p.set_defaults(handler=handler)
        return p

    for name, command in COMMANDS.items():
        p = add(name, run_data, command.help)
        p.add_argument("--user", required=True)
        p.add_argument("--channel", default="cli", help="web / agent / mcp / cli / import")
        p.add_argument("--db")
        p.add_argument("--json", help="引数をまとめた JSON(個別フラグより優先)")
        for param in command.params:
            p.add_argument(f"--{param.replace('_', '-')}", dest=param)

    add("seed", run_seed, "架空データを投入する").add_argument("--reset", action="store_true", help="既存DBを作り直す")
    p = add("seed-domains", run_seed_domains, "分野別の架空データを追加する")
    p.add_argument("--user", required=True)
    p.add_argument("--db")
    add("serve", run_serve, "Web サーバーを起動する")
    add("mcp", run_mcp, "MCP サーバーを起動する(利用者は LABGRAPH_MCP_USER)")
    p = add("backup", run_backup, "管理者CLIでSQLiteをバックアップする")
    p.add_argument("--user", required=True)
    p.add_argument("--db")
    p.add_argument("--out", required=True)
    p = add("restore", run_restore, "バックアップを新しいDBへ復元する")
    p.add_argument("--from", dest="source", required=True)
    p.add_argument("--db", required=True)
    add_admin_commands(sub)

    p = add("ask", run_ask, "AI に質問する")
    p.add_argument("--user", required=True)
    p.add_argument("--workflow", required=True)
    p.add_argument("--question", help="省略時は標準入力の JSON {question, history}")

    p = add("eval", run_eval, "質問10問で評価する")
    p.add_argument("--user")
    p.add_argument("--workflow", default="explain_decision")
    p.add_argument("--db")
    p.add_argument("--out", help="結果 JSON の保存先")
    p.add_argument("--trace", action="store_true", help="ツールの入出力も記録する")
    p.add_argument("--commit", default="unknown", help="--trace 用: Git コミット番号")
    p.add_argument("--limit", type=int, help="先頭から実行する質問数")
    p.add_argument("--set", dest="question_set",
                   choices=("standard", "standard2", "heldout", "fresh", "fresh2", "domain", "domain-heldout"),
                   default="standard", help="評価セット(standard / standard2 / heldout / fresh / fresh2 / domain)")
    return parser


def add_admin_commands(sub) -> None:
    specs = {
        "admin-bootstrap": "最初の管理者を作る",
        "user-add": "利用者を追加する",
        "user-password": "利用者のパスワードを再設定する",
        "user-disable": "利用者を無効化する",
        "project-add": "プロジェクトを作る",
        "member-add": "プロジェクトに利用者を追加する",
        "member-remove": "プロジェクトから利用者を外す",
        "user-list": "利用者一覧を表示する",
        "project-list": "プロジェクト一覧を表示する",
    }
    for name, help_text in specs.items():
        parser = sub.add_parser(name, help=help_text, description=help_text)
        parser.set_defaults(handler=run_admin)
        parser.add_argument("--db")
        if name != "admin-bootstrap":
            parser.add_argument("--user", required=True)
        if name in ("admin-bootstrap", "user-add", "user-password", "user-disable", "member-add", "member-remove"):
            parser.add_argument("--name", required=True)
        if name in ("project-add", "member-add", "member-remove"):
            parser.add_argument("--project", required=True)


# ---------- データ操作(全コマンド共通) ----------
def run_data(args) -> int:
    flags = {name: getattr(args, name) for name in COMMANDS[args.command].params if getattr(args, name) is not None}
    result = execute(args.command, args.user, args.json, flags=flags, channel=args.channel, db=args.db)
    print(json.dumps(result, ensure_ascii=False))
    return 1 if is_error(result) else 0


# ---------- アプリ機能(重いライブラリは使うときだけ読み込む) ----------
def run_seed(args) -> int:
    from features import seed
    return seed.main(args.reset)


def run_seed_domains(args) -> int:
    from features import seed_domains
    return seed_domains.main(args.user, args.db)


def run_serve(args) -> int:
    from features import web
    web.main()
    return 0


def run_mcp(args) -> int:
    from features import mcp_server
    mcp_server.main()
    return 0


def run_backup(args) -> int:
    from features import backup
    return backup.main_backup(args.user, args.out, args.db)


def run_restore(args) -> int:
    from features import backup
    return backup.main_restore(args.source, args.db)


def run_admin(args) -> int:
    from features import admin
    return admin.main(args.command, getattr(args, "user", None), getattr(args, "name", None),
                      getattr(args, "project", None), args.db)


def run_ask(args) -> int:
    from features import agent
    payload = {"question": args.question} if args.question else json.load(sys.stdin)
    result = agent.ask(args.user, args.workflow, payload.get("question", ""), payload.get("history"))
    print(json.dumps(result, ensure_ascii=False))
    return 1 if is_error(result) else 0


def run_eval(args) -> int:
    from features import evaluate
    if args.question_set in ("domain", "domain-heldout"):
        from features import eval_domain_heldout, eval_domain_questions
        questions = eval_domain_questions.QUESTIONS
        if args.question_set == "domain-heldout":
            questions = eval_domain_heldout.QUESTIONS
        return evaluate.run_domain(args.user, args.db, args.out, args.trace, args.commit, args.limit,
                                   questions, args.question_set)
    return evaluate.run(args.user, args.workflow, args.db, args.out, args.trace, args.commit, args.limit,
                        args.question_set)


if __name__ == "__main__":
    sys.exit(main())

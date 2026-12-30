# tests/test_architecture.py
# ============================================================
# Usage:
# ============================================================

"""AGENTS.md で定義したトップダウン規則を機械的に検査する。LAYERS が依存方向の実行可能な基準。"""
import ast
import re
import symtable
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_LINES = 200
MAX_WIDTH = 120
SQL_ALLOWED = {"features.seed"}
# 上の行ほど土台。モジュールは「自分より上の行に書かれたもの(=下位)」だけを import できる。
LAYERS = [
    ["lib.config", "lib.db"],
    ["lib.access", "lib.auth"],
    ["lib.nodes", "lib.graph", "lib.admin"],
    ["lib.proposals", "lib.tasks", "lib.discussions", "lib.backup"],
    ["lib.importer"],
    ["features.commands", "features.llm", "features.agent_tools", "features.agent_evidence", "features.agent_format", "features.agent_prefetch", "features.web_models",
     "features.agent_state", "features.eval_questions", "features.eval_domain_questions",
     "features.eval_domain_heldout", "features.eval_helpers",
     "features.eval_report", "features.eval_scoring", "features.seed", "features.seed_domains",
     "features.admin", "features.backup", "features.web_auth", "features.web_metadata", "features.web_tasks", "features.web_discussions"],
    ["features.agent", "features.mcp_server", "features.web_session", "features.web_startup"],
    ["features.web", "features.evaluate"],
    ["labgraph"],
]
RANK = {module: rank for rank, row in enumerate(LAYERS) for module in row}
PROJECT = {"lib", "features", "labgraph", "tests", "deploy"}
SQL = re.compile(r"\b(SELECT\s[\s\S]+?\sFROM\s|INSERT\s+(OR\s+\w+\s+)?INTO\s|UPDATE\s+\w+\s+SET\s|"
                 r"DELETE\s+FROM\s|CREATE\s+(VIRTUAL\s+)?(TABLE|INDEX|TRIGGER)\s|PRAGMA\s+\w)", re.IGNORECASE)


def sources() -> dict[str, str]:
    """対象: labgraph.py, features/, lib/(中身のある __init__.py も含む)。"""
    paths = [ROOT / "labgraph.py", *(ROOT / "features").rglob("*.py"), *(ROOT / "lib").rglob("*.py")]
    found = {}
    for path in paths:
        text = path.read_text(encoding="utf-8")
        if path.name != "__init__.py" or text.strip():
            found[".".join(path.relative_to(ROOT).with_suffix("").parts)] = text
    return found


def imported_modules(source: str) -> list[str]:
    names = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level:
            names.append("(相対import)")
        elif isinstance(node, ast.ImportFrom) and node.module in ("lib", "features"):
            names += [f"{node.module}.{a.name}" for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names.append(node.module)
        elif isinstance(node, ast.Name) and node.id == "__import__":
            names.append("importlib")  # 文字列指定の import も禁止
    return names


def layer_errors(module: str, source: str) -> list[str]:
    if module not in RANK:
        return [f"{module}: LAYERS に登録してください"]
    errors = []
    for name in imported_modules(source):
        if name in ("(相対import)", "importlib"):
            errors.append(f"{module}: {name} は使わない")
        elif name.split(".")[0] not in PROJECT:
            continue
        elif RANK.get(name, len(LAYERS)) >= RANK[module]:
            errors.append(f"{module}: {name} は下位ではないので import できない")
        elif module == "labgraph" and not name.startswith("features."):
            errors.append(f"{module}: {name} を直接使わず features/ を通す")
    return errors


def sql_errors(module: str, source: str) -> list[str]:
    if module.startswith("lib.") or module in SQL_ALLOWED:
        return []
    errors = [f"{module}: sqlite3 は lib/ だけ" for name in imported_modules(source) if name == "sqlite3"]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and SQL.search(node.value):
            errors.append(f"{module}:{node.lineno}: SQL 文は lib/ に書く")
        if isinstance(node, ast.Attribute) and node.attr in ("execute", "executemany", "executescript"):
            errors.append(f"{module}:{node.lineno}: .{node.attr} は lib/ だけ")
    return errors


def order_errors(module: str, source: str) -> list[str]:
    """関数の本体が、同じファイルの「自分より上の関数」を参照していたら違反。"""
    defs = (ast.FunctionDef, ast.AsyncFunctionDef)
    line = {node.name: node.lineno for node in ast.parse(source).body if isinstance(node, defs)}
    errors = []
    for table in symtable.symtable(source, module, "exec").get_children():
        caller = table.get_name()
        if table.get_type() != "function" or caller not in line:
            continue
        errors += [f"{module}: {name}() は {caller}() より下に書く" for name in sorted(global_names(table))
                   if name != caller and name in line and line[name] < line[caller]]
    return errors


def global_names(table) -> set[str]:
    """関数の中(入れ子の関数・lambda を含む)で参照しているモジュール直下の名前。"""
    names = {s.get_name() for s in table.get_symbols() if s.is_global() and s.is_referenced()}
    for child in table.get_children():
        names |= global_names(child)
    return names


def size_errors(module: str, source: str) -> list[str]:
    lines = source.splitlines()
    errors = [f"{module}: {len(lines)} 行({MAX_LINES} 行まで)"] if len(lines) > MAX_LINES else []
    return errors + [f"{module}:{number}: {len(text)} 文字({MAX_WIDTH} 文字まで)"
                     for number, text in enumerate(lines, 1) if len(text) > MAX_WIDTH]


class TopDown(unittest.TestCase):
    def check(self, rule):
        errors = [e for module, source in sorted(sources().items()) for e in rule(module, source)]
        self.assertEqual(errors, [], "\n" + "\n".join(errors))

    def test_1_one_way_imports(self):
        self.check(layer_errors)
        self.assertEqual(sorted(set(RANK) - set(sources())), [], "LAYERS に存在しないモジュールがある")

    def test_2_no_sql_outside_lib(self):
        self.check(sql_errors)

    def test_3_caller_above_callee(self):
        self.check(order_errors)

    def test_4_file_size(self):
        self.check(size_errors)


class CheckersDetectViolations(unittest.TestCase):
    """検査そのものが違反を見つけられることの確認。"""

    def test_layer(self):
        self.assertTrue(layer_errors("lib.db", "from features import web"))
        self.assertTrue(layer_errors("lib.nodes", "def f():\n    from lib.graph import trace"))  # 同じ行どうし
        self.assertTrue(layer_errors("labgraph", "from lib.db import connect"))  # 層の飛び越し
        self.assertTrue(layer_errors("features.new_file", ""))  # 未登録
        self.assertTrue(layer_errors("lib.db", "web = __import__('features.web')"))
        self.assertFalse(layer_errors("features.web", "from features import agent\nfrom lib import auth"))

    def test_sql(self):
        self.assertTrue(sql_errors("features.web", "q = 'select * from users'"))
        self.assertTrue(sql_errors("features.web", "def f(conn, q):\n    conn.execute(q)"))
        self.assertFalse(sql_errors("features.seed", "q = 'INSERT INTO users VALUES (1)'"))
        self.assertFalse(sql_errors("features.web", "execute('search', 'sato')"))

    def test_order(self):
        self.assertTrue(order_errors("m", "def helper():\n    pass\ndef main():\n    helper()"))
        self.assertTrue(order_errors("m", "def helper():\n    pass\ndef main():\n    return lambda: helper()"))
        self.assertFalse(order_errors("m", "def main():\n    helper()\ndef helper():\n    helper()"))
        self.assertFalse(order_errors("m", "def dep():\n    pass\ndef route(x=dep):\n    pass"))  # 定義時の参照
        self.assertFalse(order_errors("m", "def run():\n    pass\ndef main(run):\n    run()"))  # 同名の引数

    def test_size(self):
        self.assertTrue(size_errors("m", "\n" * 201))
        self.assertTrue(size_errors("m", "x" * 121))
        self.assertFalse(size_errors("m", "x\n" * 200))

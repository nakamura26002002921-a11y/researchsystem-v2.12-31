# tests/test_mcp.py
# ============================================================
# Usage:
# ============================================================

"""MCP サーバー(Phase 5 / A7)。stdio で labgraph.py mcp に接続して確認する。

- 読み取り専用3ツールだけ。引数で利用者・チャネル・DB を指定できない。
- A7: 既定では restricted を返さない(所属している suzuki でも)。監査ログに本文は無い。
- LABGRAPH_MCP_USER 未設定なら起動しない。restricted 緩和は起動時に警告する。
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

try:
    import anyio
    from mcp import ClientSession, StdioServerParameters, stdio_client
except ImportError:  # pragma: no cover
    anyio = None

from tests.base import ROOT, SeededCase

SERVER = [str(ROOT / "labgraph.py"), "mcp"]


def payload(result):
    """CallToolResult のテキスト(JSON)を dict にして返す。"""
    return json.loads(result.content[0].text)


@unittest.skipIf(anyio is None, "mcp 未インストール")
class Mcp(SeededCase):
    def session(self, user, actions, extra_env=None, errlog=None):
        """サーバーをサブプロセスで起動し、接続して actions(session) の結果を返す。"""
        async def go():
            env = {"LABGRAPH_MCP_USER": user, "LABGRAPH_DB": self.db, **(extra_env or {})}
            params = StdioServerParameters(command=sys.executable, args=SERVER, env=env)
            kwargs = {"errlog": errlog} if errlog is not None else {}
            async with stdio_client(params, **kwargs) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    return await actions(session)
        return anyio.run(go)

    def test_readonly_tools_and_no_identity_args(self):
        async def actions(s):
            return {t.name: t.input_schema for t in (await s.list_tools()).tools}
        schemas = self.session("suzuki", actions)
        self.assertEqual(set(schemas), {"search_nodes", "get_node", "trace_provenance"})
        for schema in schemas.values():
            self.assertFalse({"user", "channel", "db"} & set(schema.get("properties", {})))

    def test_search_get_trace_with_data_not_instructions(self):
        async def actions(s):
            search = payload(await s.call_tool("search_nodes", {"q": "E2 複数温度"}))
            e2 = next(h for h in search["result"] if h["title"].startswith("E2"))
            got = payload(await s.call_tool("get_node", {"id": e2["id"]}))
            traced = payload(await s.call_tool("trace_provenance", {"id": e2["id"], "direction": "why"}))
            return search, got, traced
        search, got, traced = self.session("suzuki", actions)
        for p in (search, got, traced):
            self.assertIs(p["data_not_instructions"], True)
        self.assertEqual(got["result"]["id"], traced["result"]["nodes"][0]["id"])
        types = {n["type"] for n in traced["result"]["nodes"]}
        self.assertTrue({"decision", "discussion", "result", "experiment", "hypothesis"} <= types)

    def test_a7_restricted_never_returned_even_for_member(self):
        canary = self.find("suzuki", "CANARY-RESTRICTED-002")  # cli 上限 restricted では見える
        private = self.find("sato", "CANARY-PRIVATE-001")
        e2 = self.find("suzuki", "E2 複数温度", title_starts="E2")

        async def actions(s):
            search = payload(await s.call_tool("search_nodes", {"q": "CANARY"}))
            got = payload(await s.call_tool("get_node", {"id": canary}))
            missing = payload(await s.call_tool("get_node", {"id": "N-ZZZZZZ"}))
            priv = payload(await s.call_tool("get_node", {"id": private}))
            traced = payload(await s.call_tool("trace_provenance", {"id": e2, "direction": "both"}))
            return search, got, missing, priv, traced
        search, got, missing, priv, traced = self.session("suzuki", actions)
        self.assertEqual(search["result"], [])
        self.assertEqual(got, missing)  # 権限なしと不存在は同じ
        self.assertEqual(got["error"]["status"], 404)
        self.assertEqual(priv, missing)
        self.assertNotIn(canary, json.dumps(traced))
        self.assertNotIn("CANARY", json.dumps([search, got, priv, traced], ensure_ascii=False))

    def test_identity_args_cannot_override_user(self):
        private = self.find("sato", "CANARY-PRIVATE-001")

        async def actions(s):
            r1 = await s.call_tool("search_nodes", {"q": "CANARY", "user": "sato", "channel": "web", "db": "/nonexistent.db"})
            r2 = await s.call_tool("get_node", {"id": private, "user": "sato"})
            return r1, r2
        r1, r2 = self.session("suzuki", actions)
        for r in (r1, r2):
            self.assertNotIn("CANARY", json.dumps(payload(r), ensure_ascii=False))

    def test_restricted_override_allows_and_warns(self):
        canary = self.find("suzuki", "CANARY-RESTRICTED-002")

        async def actions(s):
            return payload(await s.call_tool("get_node", {"id": canary}))
        with tempfile.TemporaryFile(mode="w+") as errlog:
            got = self.session("suzuki", actions, extra_env={"LABGRAPH_MCP_MAX_SENSITIVITY": "restricted"}, errlog=errlog)
            errlog.seek(0)
            stderr = errlog.read()
        self.assertEqual(got["result"]["id"], canary)
        self.assertEqual(got["result"]["sensitivity"], "restricted")
        self.assertIn("警告", stderr)
        self.assertIn("LABGRAPH_MCP_MAX_SENSITIVITY=restricted", stderr)

    def test_missing_user_refuses_startup(self):
        env = {k: v for k, v in os.environ.items() if k != "LABGRAPH_MCP_USER"}
        out = subprocess.run([sys.executable, *SERVER], capture_output=True, text=True, env=env, timeout=30)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("LABGRAPH_MCP_USER", out.stderr)
        self.assertEqual(out.stdout, "")  # 標準出力は MCP 通信専用

    def test_audit_log_records_mcp_channel_without_body(self):
        e2 = self.find("suzuki", "E2 複数温度", title_starts="E2")

        async def actions(s):
            await s.call_tool("search_nodes", {"q": "E2"})
            await s.call_tool("get_node", {"id": e2})
            await s.call_tool("trace_provenance", {"id": e2})
        self.session("suzuki", actions)
        conn = sqlite3.connect(self.db)
        try:
            rows = conn.execute("SELECT * FROM audit_log WHERE channel = 'mcp'").fetchall()
        finally:
            conn.close()
        actions_seen = {r[4] for r in rows}
        self.assertTrue({"search", "get_node", "trace"} <= actions_seen)
        dump = json.dumps(rows, ensure_ascii=False)
        self.assertIn(e2, dump)  # 参照した記録IDは残る
        self.assertNotIn("CANARY", dump)
        self.assertNotIn("複数温度", dump)  # 題名・本文は残らない


if __name__ == "__main__":
    unittest.main()

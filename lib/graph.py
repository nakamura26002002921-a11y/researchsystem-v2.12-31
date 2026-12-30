# lib/graph.py
# ============================================================
# Usage:
# ============================================================

"""エッジ(記録どうしの関係)と来歴。両端が見えるときだけエッジも見える。"""
from collections import deque

from lib.access import Actor, LGError, find_visible, visible_row
from lib.config import edge_allowed, load_schema
from lib.db import audit, new_id, node_origin, now

MAX_TRACE = 50


def add_edge(conn, actor: Actor, src_id: str, type: str, dst_id: str, note: str = "") -> dict:
    """両端が見え、src の owner である場合だけ追加できる。同じエッジは既存を返す(冪等)。"""
    src, dst = visible_row(conn, actor, src_id), visible_row(conn, actor, dst_id)
    if src["owner_id"] != actor.user_id:
        raise LGError("エッジを追加できるのは src の owner のみです", 403)
    if not edge_allowed(load_schema(), type, src["type"], dst["type"]):
        raise LGError(f"未定義のエッジ型か組み合わせです: {type}")
    old = conn.execute(
        "SELECT * FROM edges WHERE src_id=? AND type=? AND dst_id=?", (src_id, type, dst_id)).fetchone()
    if old is not None:
        audit(conn, actor, "add_edge", [src_id, dst_id])
        return dict(old)
    edge_id = new_id(conn, "E", "edges")
    conn.execute("INSERT INTO edges VALUES (?,?,?,?,?,?,?)",
                 (edge_id, src_id, type, dst_id, note, actor.user_id, now()))
    audit(conn, actor, "add_edge", [src_id, dst_id])
    return dict(conn.execute("SELECT * FROM edges WHERE id = ?", (edge_id,)).fetchone())


def neighbors(conn, actor: Actor, node_id: str) -> dict:
    """見えるノードとの間のエッジだけ返す(両端が見えるときだけエッジも見える)。"""
    root = visible_row(conn, actor, node_id)
    out, inc = [], []
    for e in conn.execute("SELECT * FROM edges WHERE src_id=? OR dst_id=? ORDER BY created_at, id",
                          (node_id, node_id)).fetchall():
        other_id = e["dst_id"] if e["src_id"] == node_id else e["src_id"]
        other = find_visible(conn, actor, other_id)
        if other is None:
            continue
        entry = {"edge": dict(e), "node": {k: other[k] for k in ("id", "type", "title")}}
        (out if e["src_id"] == node_id else inc).append(entry)
    audit(conn, actor, "neighbors", [node_id])
    return {"node": {k: root[k] for k in ("id", "type", "title")}, "out": out, "in": inc}


def trace(conn, actor: Actor, node_id: str, direction: str = "why", depth: int = 4) -> dict:
    """why=出力エッジ(根拠)、impact=入力エッジ(影響)をたどる。循環に耐え、最大50ノード。
    見えないノードの先へは進まない。各エントリの direction は到達の向き(out/in)。"""
    if direction not in ("why", "impact", "both"):
        raise LGError("direction は why / impact / both のいずれかです")
    if depth < 0:
        raise LGError("depth は 0 以上で指定してください")
    root = visible_row(conn, actor, node_id)
    entries = [_trace_entry(conn, root, 0, None, None, None)]
    seen, queue = {node_id}, deque([(node_id, 0)])
    while queue and len(entries) < MAX_TRACE:
        cur, d = queue.popleft()
        if d >= depth:
            continue
        sql = {"why": "src_id = ?", "impact": "dst_id = ?", "both": "(src_id = ? OR dst_id = ?)"}[direction]
        params = (cur, cur) if direction == "both" else (cur,)
        for e in conn.execute(f"SELECT * FROM edges WHERE {sql} ORDER BY created_at, rowid", params):
            went_out = e["src_id"] == cur
            other_id = e["dst_id"] if went_out else e["src_id"]
            if other_id in seen or len(entries) >= MAX_TRACE:
                continue
            other = find_visible(conn, actor, other_id)
            if other is None:
                continue
            seen.add(other_id)
            entries.append(_trace_entry(conn, other, d + 1, e["type"],
                                        "out" if went_out else "in", cur))
            queue.append((other_id, d + 1))
    audit(conn, actor, "trace", [x["id"] for x in entries])
    return {"root": node_id, "direction": direction, "depth": depth, "nodes": entries}


def _trace_entry(conn, row, depth, via, direction, from_id) -> dict:
    return {"id": row["id"], "title": row["title"], "type": row["type"],
            "origin": node_origin(conn, row["id"]), "depth": depth, "via": via,
            "direction": direction, "from": from_id}

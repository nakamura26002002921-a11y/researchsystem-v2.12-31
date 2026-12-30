# features/web.py
# ============================================================
# Usage:
# ============================================================

"""Web サーバー(薄い層)。やることは「ログイン確認 → execute() を呼ぶ → 結果を返す」だけ。
権限の判定はここでは行わない(lib/ に一本化。ここは誰としてコマンドを呼ぶかを決めるだけ)。

起動: python3 labgraph.py serve        (127.0.0.1:8000 のみで待ち受ける。1ワーカー固定)
"""
import sys
import threading

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from features import agent
from features.commands import execute, is_error
from features.web_models import (
    Chat,
    Decision,
    EdgeCreate,
    NodeCreate,
    NodeUpdate,
)
from features.web_auth import build_router
from features.web_metadata import build_router as build_metadata_router
from features.web_tasks import build_router as build_tasks_router
from features.web_discussions import build_router as build_discussions_router
from features.web_session import build_router as build_session_router
from features.llm import is_external_llm
from features.web_startup import check_startup
from lib.config import ROOT, db_path, env

COOKIE = "labgraph_session"
HOSTS = {"127.0.0.1", "localhost"}
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)  # CORS は設定しない(許可しない)
histories: dict[str, dict] = {}  # 会話履歴。ログインセッションごと・プロセス内メモリのみ
histories_lock = threading.Lock()
session_router, current_user = build_session_router(COOKIE, db_path, env, is_external_llm,
                                                    histories, histories_lock)


@app.middleware("http")
async def guards(request: Request, call_next):
    host = request.headers.get("host", "").split(":")[0]
    if host not in HOSTS:  # DNS リバインディング対策
        return JSONResponse({"detail": "許可されていない Host です"}, status_code=421)
    is_api = request.url.path.startswith("/api")
    if is_api and request.method in ("POST", "PATCH", "PUT", "DELETE"):
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return JSONResponse({"detail": "状態を変える API は application/json のみ受け付けます"}, status_code=415)
    response = await call_next(request)
    if is_api:
        response.headers["Cache-Control"] = "no-store"  # 共有端末に前の利用者のデータを残さない
    return response


# ---------- 参照・編集 ----------
@app.get("/api/search")
def search(q: str = "", type: str | None = None, project_id: int | None = None, user=Depends(current_user)):
    return run("search", user, {"q": q, "type": type, "project_id": project_id})


@app.post("/api/nodes", status_code=201)
def create_node(body: NodeCreate, user=Depends(current_user)):
    return run("create_node", user, body.model_dump())


@app.get("/api/nodes/{node_id}")
def get_node(node_id: str, user=Depends(current_user)):
    return run("get_node", user, {"id": node_id})


@app.patch("/api/nodes/{node_id}")
def update_node(node_id: str, body: NodeUpdate, user=Depends(current_user)):
    return run("update_node", user, {"id": node_id, **body.model_dump(exclude_unset=True)})


@app.get("/api/nodes/{node_id}/neighbors")
def neighbors(node_id: str, user=Depends(current_user)):
    return run("neighbors", user, {"id": node_id})


@app.get("/api/nodes/{node_id}/trace")
def trace(node_id: str, direction: str = "why", depth: int = 4, user=Depends(current_user)):
    return run("trace", user, {"id": node_id, "direction": direction, "depth": depth})


@app.post("/api/edges", status_code=201)
def add_edge(body: EdgeCreate, user=Depends(current_user)):
    return run("add_edge", user, {"src": body.src_id, "type": body.type, "dst": body.dst_id, "note": body.note})


# ---------- AI への質問と提案 ----------
@app.post("/api/chat")
def chat(request: Request, body: Chat, user=Depends(current_user)):
    token = request.cookies.get(COOKIE, "")
    with histories_lock:
        history = histories.get(token)
    data = agent.ask(user["name"], body.workflow, body.question, history, db=db_path())
    if is_error(data):
        raise HTTPException(data["status"], data["error"])
    with histories_lock:
        history = data.pop("history")
        history["_user_id"] = user["id"]
        histories[token] = history
    return data


@app.get("/api/proposals")
def proposals(user=Depends(current_user)):
    return run("proposals", user)


@app.post("/api/proposals/{proposal_id}/decide")
def decide(proposal_id: str, body: Decision, user=Depends(current_user)):
    return run("decide", user, {"id": proposal_id, "approve": body.approve})


def main() -> None:
    import uvicorn

    check_startup()
    if not db_path().exists():
        sys.exit(f"DB が見つかりません: {db_path()}。先に `python3 labgraph.py seed --reset` を実行してください。")
    host = env("LABGRAPH_BIND_HOST", "127.0.0.1")  # Compose の app だけ 0.0.0.0 にする。Host 検証は緩めない
    uvicorn.run(app, host=host, port=8000, workers=1)


# ---------- コマンド実行 ----------
def run(command: str, user, params: dict | None = None):
    """コマンドを channel=web で実行する。失敗は HTTP エラーに変換する。"""
    data = execute(command, user["name"], params, channel="web", db=db_path())
    if is_error(data):
        raise HTTPException(data["status"], data["error"])
    return data

app.include_router(build_router(current_user, COOKIE, histories, histories_lock))
app.include_router(session_router)
app.include_router(build_metadata_router(current_user, run))
app.include_router(build_tasks_router(current_user, run))
app.include_router(build_discussions_router(current_user, run))
# 静的ファイル。これより後に登録した API は隠れるので、必ず末尾に置く
app.mount("/", StaticFiles(directory=ROOT / "web" / "static", html=True), name="web")

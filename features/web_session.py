# features/web_session.py
# ============================================================
# Usage:
# ============================================================

"""Webのセッション確認と認証API。"""
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from features.web_models import Login
from lib import auth
from lib.db import connect


def build_router(cookie, db_path, env, external_llm, histories, histories_lock):
    router = APIRouter()

    def current_user(request: Request):
        conn = connect(db_path())
        try:
            row = auth.session_user(conn, request.cookies.get(cookie, ""))
        finally:
            conn.close()
        if row is None:
            raise HTTPException(401, "ログインしてください")
        return row

    @router.post("/api/login")
    def login(body: Login, response: Response):
        conn = connect(db_path())
        try:
            user_id = auth.authenticate(conn, body.name, body.password)
            if user_id is None:
                raise HTTPException(401, "ユーザー名またはパスワードが正しくありません")
            token = auth.create_session(conn, user_id)
            conn.commit()
        finally:
            conn.close()
        response.set_cookie(cookie, token, max_age=auth.SESSION_DAYS * 86400,
                            httponly=True, samesite="strict", path="/")
        return {"name": body.name}

    @router.post("/api/logout")
    def logout(request: Request, response: Response):
        token = request.cookies.get(cookie, "")
        conn = connect(db_path())
        try:
            auth.delete_session(conn, token)
            conn.commit()
        finally:
            conn.close()
        with histories_lock:
            histories.pop(token, None)
        response.delete_cookie(cookie, path="/")
        return {"detail": "ログアウトしました"}

    @router.get("/api/me")
    def me(user=Depends(current_user)):
        return {"id": user["id"], "name": user["name"], "llm_mode": env("LLM_MODE", "mock"),
                "llm_external": external_llm()}

    return router, current_user

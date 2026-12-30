# features/web_auth.py
# ============================================================
# Usage:
# ============================================================

"""Web認証の追加API。web.pyから依存関数とセッション履歴を受け取る。"""
import threading

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from lib import auth
from lib.config import db_path
from lib.db import connect


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str
    new_password: str


def build_router(current_user, cookie: str, histories: dict, histories_lock: threading.Lock) -> APIRouter:
    router = APIRouter()

    @router.post("/api/password")
    def change_password(body: PasswordChange, request: Request, user=Depends(current_user)):
        token = request.cookies.get(cookie, "")
        conn = connect(db_path())
        try:
            error = auth.change_password(conn, user["id"], body.current_password, body.new_password)
            if error:
                raise HTTPException(400, error)
            auth.delete_sessions(conn, user["id"], token)
            conn.commit()
        finally:
            conn.close()
        with histories_lock:
            for key, history in list(histories.items()):
                if key != token and history.get("_user_id") == user["id"]:
                    histories.pop(key, None)
        return {"detail": "パスワードを変更しました"}

    return router

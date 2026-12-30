# features/web_discussions.py
# ============================================================
# Usage:
# ============================================================

"""記録詳細画面の議論API。権限と公開範囲はコマンド・libで検査する。"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict


class DiscussionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    body: str = ""
    visibility: str | None = None
    sensitivity: str | None = None


def build_router(current_user, run) -> APIRouter:
    router = APIRouter()

    @router.get("/api/nodes/{node_id}/discussions")
    def discussion_list(node_id: str, user=Depends(current_user)):
        return run("discussions", user, {"target": node_id})

    @router.post("/api/nodes/{node_id}/discussions", status_code=201)
    def create_discussion(node_id: str, body: DiscussionCreate, user=Depends(current_user)):
        return run("discuss", user, {"target": node_id, **body.model_dump()})

    return router

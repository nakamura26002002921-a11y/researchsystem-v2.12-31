# features/web_metadata.py
# ============================================================
# Usage:
# ============================================================

"""プロジェクト・スキーマ・ワークフローのWeb読み取りAPI。"""
from fastapi import APIRouter, Depends

from lib.config import load_schema, load_workflows


def build_router(current_user, run) -> APIRouter:
    router = APIRouter()

    @router.get("/api/projects")
    def projects(user=Depends(current_user)):
        return run("projects", user)

    @router.get("/api/schema")
    def schema(user=Depends(current_user)):
        data = load_schema()
        return {"node_types": data["node_types"], "edge_types": data["edge_types"],
                "type_labels": data.get("type_labels", {})}

    @router.get("/api/workflows")
    def workflows(user=Depends(current_user)):
        keys = ("name", "label", "description", "example_questions")
        return [{key: flow[key] for key in keys} for flow in load_workflows().values()]

    return router

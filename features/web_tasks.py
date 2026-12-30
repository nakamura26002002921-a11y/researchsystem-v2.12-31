# features/web_tasks.py
# ============================================================
# Usage:
# ============================================================

"""タスクのWeb API。入力をコマンドの形に変換するだけで、権限はlibに委ねる。"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TaskCreate(Strict):
    title: str
    body: str = ""
    assignee: str
    due: str | None = None
    state: str = "todo"
    project_id: int | None = None
    visibility: str = "project"
    sensitivity: str = "internal"


class TaskState(Strict):
    version: int
    state: str


def build_router(current_user, run) -> APIRouter:
    router = APIRouter()

    @router.get("/api/tasks")
    def task_list(state: str | None = None, user=Depends(current_user)):
        return run("tasks", user, {"state": state})

    @router.post("/api/tasks", status_code=201)
    def create_task(body: TaskCreate, user=Depends(current_user)):
        attrs = {"assignee": body.assignee, "due": body.due, "state": body.state}
        return run("create_node", user, {
            "type": "task", "title": body.title, "body": body.body,
            "project_id": body.project_id, "visibility": body.visibility,
            "sensitivity": body.sensitivity, "attrs": attrs,
        })

    @router.patch("/api/tasks/{task_id}/state")
    def set_task_state(task_id: str, body: TaskState, user=Depends(current_user)):
        return run("set_task_state", user, {
            "id": task_id, "version": body.version, "state": body.state,
        })

    return router

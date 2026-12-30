# features/web_models.py
# ============================================================
# Usage:
# ============================================================

"""Web API が受け取る JSON の形。未知の項目は拒否する。"""
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Strict):
    name: str
    password: str


class NodeCreate(Strict):
    type: str
    title: str
    body: str = ""
    project_id: int | None = None
    visibility: str = "private"
    sensitivity: str = "internal"
    attrs: dict[str, Any] = Field(default_factory=dict)


class NodeUpdate(Strict):
    version: int
    title: str | None = None
    body: str | None = None
    attrs: dict[str, Any] | None = None
    visibility: str | None = None
    sensitivity: str | None = None
    reason: str = ""


class EdgeCreate(Strict):
    src_id: str
    type: str
    dst_id: str
    note: str = ""


class Chat(Strict):
    workflow: str
    question: str


class Decision(Strict):
    approve: bool

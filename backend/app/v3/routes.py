"""V3 计划确认入口。只在 V3_SESSION_GRAPH_ENABLED 为真时由 main 挂上。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends
from langgraph.types import Command
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.core.errors import ErrorCode, raise_app_error
from app.v3.checkpointer import SqliteSessionSaver, default_checkpoint_path
from app.v3.session_graph import compile_session_graph, interrupt_value, thread_config


class PlanGateRequest(BaseModel):
    action: Literal["confirm", "regenerate", "revise_report", "review_report"] | None = None
    regeneration_strategy: str | None = None
    additional_instruction: str = Field(default="", max_length=200)


def build_v3_router(checkpoint_path: str | Path | None = None) -> APIRouter:
    saver = SqliteSessionSaver(checkpoint_path or default_checkpoint_path())
    graph = compile_session_graph(saver)
    router = APIRouter(prefix="/v3/interviews", tags=["v3-session-graph"])

    @router.post("/{session_id}/plan-gate")
    def plan_gate(
        session_id: str,
        request: PlanGateRequest | None = None,
        current_user: dict = Depends(get_current_user),
    ) -> dict[str, Any]:
        config = thread_config(session_id)
        payload = request or PlanGateRequest()
        if payload.action is None:
            result = graph.invoke({"user_id": current_user["id"], "session_id": session_id}, config)
        else:
            result = graph.invoke(Command(resume=payload.model_dump()), config)
        return _gate_response(result)

    return router


def _gate_response(result: dict[str, Any]) -> dict[str, Any]:
    preview = interrupt_value(result)
    if preview is not None:
        return {"paused": True, "preview": preview}
    if result.get("outcome") == "rejected":
        error = result.get("error") or {}
        code_text = str(error.get("code") or ErrorCode.INTERVIEW_CONFIG_INVALID.value)
        try:
            code = ErrorCode(code_text)
        except ValueError:
            code = ErrorCode.INTERVIEW_CONFIG_INVALID
        raise_app_error(
            int(error.get("status_code") or 409),
            code,
            str(error.get("message") or "计划确认未完成"),
        )
    return {
        "paused": False,
        "outcome": result.get("outcome"),
        "result": result.get("result"),
    }

"""计划确认的 SessionGraph。

只在计划预览处 interrupt。每一轮面试回答仍走现有回复图。
报告驳回修订不在这一刀：收到 revise_report 会拒绝，不调用评估。
开关默认关闭，且不在导入时编译图。
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import HTTPException
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from typing_extensions import TypedDict

from app.services.interview_planning_service import InterviewPlanningService
from app.v3.checkpointer import SqliteSessionSaver


REPORT_REVIEW_ENABLED = False

Outcome = Literal["ready", "confirmed", "regenerated", "rejected", "already_confirmed"]


class SessionGraphState(TypedDict, total=False):
    user_id: int
    session_id: str
    preview: dict[str, Any]
    decision: dict[str, Any]
    result: dict[str, Any]
    error: dict[str, Any]
    outcome: Outcome


def session_graph_enabled() -> bool:
    from app.core.config import settings

    return bool(settings.V3_SESSION_GRAPH_ENABLED)


def compile_session_graph_if_enabled(
    checkpointer: SqliteSessionSaver,
    planning_service: InterviewPlanningService | None = None,
):
    if not session_graph_enabled():
        return None
    return compile_session_graph(checkpointer, planning_service=planning_service)


def compile_session_graph(
    checkpointer: SqliteSessionSaver,
    planning_service: InterviewPlanningService | None = None,
):
    service = planning_service or InterviewPlanningService()
    builder = StateGraph(SessionGraphState)
    builder.add_node("load_plan_preview", lambda state: load_plan_preview(state, service))
    builder.add_node("await_plan_decision", await_plan_decision)
    builder.add_node("apply_plan_decision", lambda state: apply_plan_decision(state, service))
    builder.add_edge(START, "load_plan_preview")
    builder.add_conditional_edges(
        "load_plan_preview",
        route_after_load,
        {"await_plan_decision": "await_plan_decision", "end": END},
    )
    builder.add_edge("await_plan_decision", "apply_plan_decision")
    builder.add_conditional_edges(
        "apply_plan_decision",
        route_after_apply,
        {"await_plan_decision": "await_plan_decision", "end": END},
    )
    return builder.compile(checkpointer=checkpointer)


def thread_config(session_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": session_id}}


def interrupt_value(result: dict[str, Any]) -> dict[str, Any] | None:
    paused = result.get("__interrupt__") or ()
    if not paused:
        return None
    return paused[0].value


def load_plan_preview(state: SessionGraphState, service: InterviewPlanningService) -> dict[str, Any]:
    user_id = int(state["user_id"])
    session_id = state["session_id"]
    detail = service.get_session_detail(user_id, session_id)
    if detail is None:
        return {"outcome": "rejected", "error": {"code": "SESSION_NOT_FOUND", "message": "面试会话不存在"}}

    status = detail["status"]
    if status == "planning":
        preview = service.generate_plan(user_id, session_id)
        return {"preview": public_plan_preview(preview), "outcome": "ready"}
    if status == "plan_ready" and detail.get("plan"):
        return {"preview": public_plan_preview(detail["plan"]), "outcome": "ready"}
    if status == "plan_confirmed" and detail.get("plan"):
        return {"preview": public_plan_preview(detail["plan"]), "outcome": "already_confirmed", "result": detail["plan"]}
    return {
        "outcome": "rejected",
        "error": {"code": "INTERVIEW_CONFIG_INVALID", "message": "当前状态不可进入计划确认"},
    }


def await_plan_decision(state: SessionGraphState) -> dict[str, Any]:
    decision = interrupt(state["preview"])
    if not isinstance(decision, dict):
        return {"decision": {"action": ""}}
    return {"decision": decision}


def apply_plan_decision(state: SessionGraphState, service: InterviewPlanningService) -> dict[str, Any]:
    decision = state.get("decision") or {}
    action = str(decision.get("action") or "").strip()
    user_id = int(state["user_id"])
    session_id = state["session_id"]

    if not REPORT_REVIEW_ENABLED and action in {"revise_report", "review_report"}:
        return {
            "outcome": "rejected",
            "error": {"code": "REPORT_REVIEW_DISABLED", "message": "报告修订不在本阶段"},
        }
    if action == "confirm":
        try:
            preview = service.confirm_plan(user_id, session_id)
        except HTTPException as exc:
            return {"outcome": "rejected", "error": _error_payload(exc)}
        return {"outcome": "confirmed", "result": public_plan_preview(preview), "preview": public_plan_preview(preview)}
    if action == "regenerate":
        try:
            preview = service.regenerate_plan(
                user_id,
                session_id,
                {
                    "regeneration_strategy": decision.get("regeneration_strategy"),
                    "additional_instruction": decision.get("additional_instruction") or "",
                },
            )
        except HTTPException as exc:
            return {"outcome": "rejected", "error": _error_payload(exc)}
        public = public_plan_preview(preview)
        return {"outcome": "regenerated", "preview": public, "result": public}
    return {
        "outcome": "rejected",
        "error": {"code": "INTERVIEW_CONFIG_INVALID", "message": "计划确认只接受 confirm 或 regenerate"},
    }


def route_after_load(state: SessionGraphState) -> str:
    if state.get("outcome") == "ready":
        return "await_plan_decision"
    return "end"


def route_after_apply(state: SessionGraphState) -> str:
    if state.get("outcome") == "regenerated":
        return "await_plan_decision"
    return "end"


def public_plan_preview(preview: dict[str, Any]) -> dict[str, Any]:
    topics = []
    for topic in preview.get("topics_preview") or []:
        topics.append(
            {
                "id": topic.get("id"),
                "name": topic.get("name"),
                "required": topic.get("required"),
                "estimated_minutes": topic.get("estimated_minutes"),
            }
        )
    return {
        "kind": "plan_confirmation",
        "session_id": preview.get("session_id"),
        "status": preview.get("status"),
        "plan_id": preview.get("plan_id"),
        "plan_version": preview.get("plan_version"),
        "topics_preview": topics,
        "regenerations_remaining": preview.get("regenerations_remaining"),
        "generation_meta": preview.get("generation_meta"),
        "candidate_summary": {
            "duration_minutes": (preview.get("candidate_summary") or {}).get("duration_minutes"),
            "focus_topics": (preview.get("candidate_summary") or {}).get("focus_topics") or [],
            "reference_summary": (preview.get("candidate_summary") or {}).get("reference_summary") or [],
            "has_jd": (preview.get("candidate_summary") or {}).get("has_jd"),
        },
    }


def _error_payload(exc: HTTPException) -> dict[str, Any]:
    detail = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
    return {"status_code": exc.status_code, **detail}

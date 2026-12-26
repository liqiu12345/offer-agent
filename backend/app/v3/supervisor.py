"""阶段路由。只选择下一步和失败后停在哪个状态，不调用模型。"""

from __future__ import annotations

from typing import Any

from app.v3.envelope import EnvelopeError, make_envelope


# 成功时：当前状态 -> (下一阶段, 会话状态)
_SUCCESS = {
    "planning": ("hitl", "plan_ready"),
    "plan_ready": ("hitl", "plan_ready"),
    "plan_confirmed": ("interview", "active"),
    "active": ("interview", "active"),
    "evaluating": ("evaluating", "completed"),
}

# 失败时停泊。评估失败不能退回 active。
_FAILURE = {
    "planning": ("planning", "planning"),
    "plan_ready": ("hitl", "plan_ready"),
    "plan_confirmed": ("hitl", "plan_confirmed"),
    "active": ("interview", "active"),
    "evaluating": ("evaluating", "evaluating"),
    "completed": ("evaluating", "completed"),
}


def route(session_status: str, *, ok: bool, event_type: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    table = _SUCCESS if ok else _FAILURE
    if session_status not in table:
        raise EnvelopeError(f"unsupported session status: {session_status}")
    target, next_status = table[session_status]
    if not ok and session_status == "evaluating" and next_status == "active":
        raise EnvelopeError("evaluation failure must not return to active")
    return make_envelope(
        sender="supervisor",
        target=target,
        event_type=event_type,
        payload=payload,
        status=next_status,
        artifacts=[{"session_status": next_status, "ok": ok}],
    )

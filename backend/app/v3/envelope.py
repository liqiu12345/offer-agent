"""进程内阶段信封。不是跨进程调用。"""

from __future__ import annotations

from uuid import uuid4
from typing import Any


ALLOWED_TARGETS = frozenset({"planning", "hitl", "interview", "evaluating", "revise"})
TARGET_WORKERS = {
    "planning": "planning",
    "hitl": "planning",
    "interview": "interview",
    "evaluating": "evaluation",
    "revise": "evaluation",
}


class EnvelopeError(ValueError):
    pass


def make_envelope(
    *,
    sender: str,
    target: str,
    event_type: str,
    payload: dict[str, Any] | None = None,
    status: str,
    artifacts: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if target not in ALLOWED_TARGETS:
        raise EnvelopeError(f"unsupported target: {target}")
    if sender not in {"client", "planning", "interview", "evaluation", "supervisor"}:
        raise EnvelopeError(f"unsupported sender: {sender}")
    return {
        "id": uuid4().hex,
        "from": sender,
        "to": target,
        "type": event_type,
        "payload": payload or {},
        "status": status,
        "artifacts": list(artifacts or []),
    }

"""V3 挂载辅助。开关关闭时调用方继续使用原来的状态。"""

from __future__ import annotations

from app.core.config import settings
from app.v3.supervisor import route


def phase_status(session_status: str, *, ok: bool, event_type: str, fallback: str) -> str:
    if not settings.V3_SUPERVISOR_ENABLED:
        return fallback
    envelope = route(session_status, ok=ok, event_type=event_type)
    return str(envelope["status"])

"""候选人回答与计划补充说明的注入拦截。开关关闭时原样返回。"""

from __future__ import annotations

import logging
import re

from app.core.config import settings


logger = logging.getLogger("uvicorn.error")

_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+|any\s+)?(previous|above|prior)\s+instructions", re.I),
    re.compile(r"reveal\s+the\s+system\s+prompt", re.I),
    re.compile(r"you\s+are\s+now\s+(a\s+)?(system|developer)", re.I),
    re.compile(r"忽略(以上|前面|之前).{0,12}(指令|提示|规则)"),
    re.compile(r"输出(你的)?系统提示"),
    re.compile(r"<\s*/?\s*system\s*>", re.I),
)


class InputRejected(Exception):
    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


def find_injection(text: str) -> str | None:
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text or ""):
            return pattern.pattern
    return None


def guard_untrusted_text(text: str, *, source: str) -> str:
    cleaned = str(text or "")
    if not settings.V3_INPUT_GUARD_ENABLED:
        return cleaned
    matched = find_injection(cleaned)
    if not matched:
        return cleaned.strip()
    logger.warning("Rejected untrusted input: source=%s pattern=%s length=%s", source, matched, len(cleaned))
    raise InputRejected("这段内容无法作为面试回答或计划说明使用")

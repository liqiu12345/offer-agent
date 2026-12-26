"""全站并发槽与会话级调用量护栏。

阈值 0 表示该轴不启用。开关关闭时调用方应直接走原回复图。
计数是调用次数和估算字符，不是供应商账单。
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any, Literal


COST_GUARD_REASON = "cost_guard_reached"
COST_GUARD_MESSAGE = "本场模拟面试已达到本次练习的模型调用上限。感谢你的回答，系统正在整理记录，评估报告将在后续版本提供。"

_holders = 0
_holders_lock = threading.Lock()


@dataclass(frozen=True)
class ReplyGuard:
    action: Literal["run", "finish", "busy"]
    reason: str = ""
    message: str = ""
    tracked: bool = False


def assess_cost(
    runtime_state: dict[str, Any],
    *,
    enabled: bool,
    max_calls: int,
    max_chars: int,
) -> ReplyGuard:
    if not enabled or (max_calls <= 0 and max_chars <= 0):
        return ReplyGuard(action="run")
    calls = int(runtime_state.get("v3_llm_calls") or 0)
    chars = int(runtime_state.get("v3_estimated_chars") or 0)
    over_calls = max_calls > 0 and calls >= max_calls
    over_chars = max_chars > 0 and chars >= max_chars
    if over_calls or over_chars:
        return ReplyGuard(action="finish", reason=COST_GUARD_REASON, message=COST_GUARD_MESSAGE)
    return ReplyGuard(action="run", tracked=True)


def record_usage(runtime_state: dict[str, Any], answer_chars: int, *, prompt_estimate: int = 800) -> dict[str, Any]:
    updated = dict(runtime_state)
    updated["v3_llm_calls"] = int(updated.get("v3_llm_calls") or 0) + 1
    updated["v3_estimated_chars"] = int(updated.get("v3_estimated_chars") or 0) + max(0, answer_chars) + max(0, prompt_estimate)
    return updated


def try_enter(limit: int) -> bool:
    global _holders
    if limit <= 0:
        return True
    with _holders_lock:
        if _holders >= limit:
            return False
        _holders += 1
        return True


def leave(limit: int) -> None:
    global _holders
    if limit <= 0:
        return
    with _holders_lock:
        _holders = max(0, _holders - 1)


def reset_concurrency_for_tests() -> None:
    global _holders
    with _holders_lock:
        _holders = 0

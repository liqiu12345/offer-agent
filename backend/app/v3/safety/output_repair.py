"""模型输出清洗。思维链只留给日志，候选人可见文本不保留这些标签。"""

from __future__ import annotations

import json
import re
from typing import Any


_THINKING = re.compile(r"<(thinking|reasoning)>(.*?)</\1>", re.I | re.S)
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


def split_thinking(text: str) -> tuple[str, str]:
    notes = [match.group(2).strip() for match in _THINKING.finditer(text or "") if match.group(2).strip()]
    visible = _THINKING.sub("", text or "").strip()
    return visible, "\n".join(notes)


def strip_fences(text: str) -> str:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = _FENCE.sub("", cleaned).strip()
    return cleaned


def parse_json_with_repair(text: str, *, attempts: int = 2) -> Any:
    visible, _thinking = split_thinking(text)
    candidate = strip_fences(visible)
    last_error: Exception | None = None
    for _ in range(max(1, attempts)):
        try:
            return json.loads(candidate)
        except json.JSONDecodeError as exc:
            last_error = exc
            match = re.search(r"(\{[\s\S]*\})", candidate)
            if not match:
                break
            candidate = match.group(1)
    if last_error:
        raise last_error
    raise ValueError("empty response")

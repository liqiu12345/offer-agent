"""把上传文本拆成可去重的题目。"""
from __future__ import annotations

import hashlib
import re


_QUESTION_SPLIT = re.compile(r"(?m)^(?:Q|问|题目)\s*[:：]\s*")
_ANSWER_LINE = re.compile(r"^(?:A|答|参考答案)\s*[:：]\s*(.*)$")
_NUMBERED_SPLIT = re.compile(r"(?m)^\s*\d+\s*[\.、]\s*")


def normalize_question(question: str) -> str:
    return " ".join((question or "").lower().split())


def question_content_hash(question: str) -> str:
    return hashlib.sha256(normalize_question(question).encode("utf-8")).hexdigest()


def file_content_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def parse_question_bank(text: str) -> list[dict[str, str]]:
    normalized = (text or "").replace("\r\n", "\n").strip()
    if not normalized:
        return []
    if _QUESTION_SPLIT.search(normalized):
        return _parse_marked(normalized)
    numbered = _NUMBERED_SPLIT.split(normalized)
    if len(numbered) > 1:
        items = [_item(part, "") for part in numbered[1:]]
        return [item for item in items if item]
    single = _item(normalized, "")
    return [single] if single else []


def _parse_marked(text: str) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    for part in _QUESTION_SPLIT.split(text)[1:]:
        question_lines: list[str] = []
        answer_lines: list[str] = []
        in_answer = False
        for line in part.splitlines():
            answer_match = _ANSWER_LINE.match(line.strip())
            if answer_match:
                in_answer = True
                if answer_match.group(1).strip():
                    answer_lines.append(answer_match.group(1).strip())
                continue
            if in_answer:
                if line.strip():
                    answer_lines.append(line.strip())
            elif line.strip():
                question_lines.append(line.strip())
        item = _item(" ".join(question_lines), " ".join(answer_lines))
        if item:
            items.append(item)
    return items


def _item(question: str, answer: str) -> dict[str, str] | None:
    cleaned = " ".join((question or "").split()).strip()
    if len(cleaned) < 6:
        return None
    return {
        "question": cleaned[:500],
        "reference_answer": " ".join((answer or "").split()).strip()[:1000],
    }

"""日志与上传文件名清洗。"""

from __future__ import annotations

import re
from pathlib import Path


_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_UNSAFE = re.compile(r"[^A-Za-z0-9._\-\u4e00-\u9fff]+")


def redact_text(text: str) -> str:
    cleaned = _EMAIL.sub("[email]", text or "")
    return _PHONE.sub("[phone]", cleaned)


def clean_filename(filename: str) -> str:
    name = Path(filename or "resume").name
    name = name.replace("..", ".")
    suffix = Path(name).suffix.lower()
    stem = Path(name).stem
    stem = _UNSAFE.sub("_", stem).strip("._") or "resume"
    if suffix not in {".pdf", ".txt", ".md", ".docx"}:
        suffix = ""
    return f"{stem}{suffix}"

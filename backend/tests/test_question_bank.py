from __future__ import annotations

import app.main  # noqa: F401
import pytest

from app.core.errors import ErrorCode
from app.db.store import init_db
from app.services.question_bank_service import QuestionBankService
from fastapi import HTTPException


@pytest.fixture()
def bank(tmp_path, monkeypatch):
    monkeypatch.setattr("app.core.config.settings.database_path", str(tmp_path / "bank.db"))
    monkeypatch.setattr("app.core.config.settings.rag_enabled", False)
    init_db()
    return QuestionBankService()


def test_import_dedup_and_version(bank: QuestionBankService) -> None:
    payload = "题目：Redis 缓存击穿怎么处理\n参考答案：互斥锁\n题目：慢查询如何排查\n答：看执行计划".encode()
    first = bank.import_file(user_id=7, role="backend", filename="q.md", content=payload)
    assert first["added"] == 2
    assert first["version"] == 1
    assert first["duplicate_file"] is False

    again = bank.import_file(user_id=7, role="backend", filename="q.md", content=payload)
    assert again["duplicate_file"] is True
    assert again["added"] == 0

    extra = "题目：接口幂等如何设计\n参考答案：唯一键".encode()
    second = bank.import_file(user_id=7, role="backend", filename="more.md", content=extra)
    assert second["added"] == 1
    assert second["version"] == 2

    listed = bank.list_items(7, "backend")
    assert listed["version"] == 2
    assert len(listed["items"]) == 3

    repeated_question = "题目：Redis 缓存击穿怎么处理\n参考答案：另一份答案".encode()
    third = bank.import_file(user_id=7, role="backend", filename="dup-q.md", content=repeated_question)
    assert third["added"] == 0
    assert third["skipped"] == 1
    assert len(bank.list_items(7, "backend")["items"]) == 3


def test_import_rejects_unknown_role(bank: QuestionBankService) -> None:
    with pytest.raises(HTTPException) as caught:
        bank.import_file(user_id=7, role="agent", filename="q.md", content="题目：如何设计 Agent 工具调用".encode())
    assert caught.value.detail["code"] == ErrorCode.QUESTION_BANK_INVALID.value

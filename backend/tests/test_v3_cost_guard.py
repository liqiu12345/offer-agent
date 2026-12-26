from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.v3.runtime.limits import (
    COST_GUARD_REASON,
    assess_cost,
    leave,
    record_usage,
    reset_concurrency_for_tests,
    try_enter,
)
from tests.test_interview_agent_step4_step5 import _auth_headers, _create_confirmed_session, _detailed_answer


client = TestClient(app)


def test_second_call_stops_when_max_calls_is_one() -> None:
    state: dict = {}
    first = assess_cost(state, enabled=True, max_calls=1, max_chars=0)
    assert first.action == "run"
    state = record_usage(state, 20, prompt_estimate=10)
    second = assess_cost(state, enabled=True, max_calls=1, max_chars=0)
    assert second.action == "finish"
    assert second.reason == COST_GUARD_REASON


def test_char_budget_stops_without_raising() -> None:
    state = record_usage({}, 50, prompt_estimate=50)
    decision = assess_cost(state, enabled=True, max_calls=0, max_chars=80)
    assert decision.action == "finish"
    assert decision.message


def test_disabled_guard_and_zero_limits_do_not_stop() -> None:
    state = {"v3_llm_calls": 9, "v3_estimated_chars": 9000}
    assert assess_cost(state, enabled=False, max_calls=1, max_chars=1).action == "run"
    assert assess_cost(state, enabled=True, max_calls=0, max_chars=0).action == "run"


def test_semaphore_allows_only_one_in_flight_task() -> None:
    reset_concurrency_for_tests()
    assert try_enter(1) is True
    assert try_enter(1) is False
    leave(1)
    assert try_enter(1) is True
    leave(1)
    reset_concurrency_for_tests()


def test_second_reply_closes_when_call_budget_is_one(monkeypatch) -> None:
    monkeypatch.setattr(settings, "V3_COST_GUARD_ENABLED", True)
    monkeypatch.setattr(settings, "V3_COST_GUARD_MAX_CALLS", 1)
    monkeypatch.setattr(settings, "V3_COST_GUARD_MAX_CHARS", 0)
    monkeypatch.setattr(settings, "V3_LLM_CONCURRENCY", 0)

    headers = _auth_headers()
    session_id, plan_json = _create_confirmed_session(headers)
    client.post(f"/api/interviews/{session_id}/activate", headers=headers)
    topic_name = plan_json["topics"][0]["name"]
    first = client.post(
        f"/api/interviews/{session_id}/reply/stream",
        headers=headers,
        json={"content": _detailed_answer(topic_name)},
    )
    assert first.status_code == 200
    midpoint = client.get(f"/api/interviews/{session_id}", headers=headers).json()
    assert midpoint["status"] == "active"

    second = client.post(
        f"/api/interviews/{session_id}/reply/stream",
        headers=headers,
        json={"content": _detailed_answer(topic_name)},
    )
    assert second.status_code == 200
    detail = client.get(f"/api/interviews/{session_id}", headers=headers).json()
    assert detail["status"] == "evaluating"
    assistant_messages = [item for item in detail["messages"] if item["role"] == "assistant"]
    assert assistant_messages[-1]["meta"]["decision_reason"] == "cost_guard_reached"

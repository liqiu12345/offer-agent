import app.main  # noqa: F401

from fastapi.testclient import TestClient

from app.agent.interview.decide import _annotate_difficulty
from app.core.config import settings
from app.core.logging_utils import _serialize_payload
from app.main import app
from app.services.resume_service import _logged_filename
from app.v3.mount import phase_status
from tests.test_interview_evaluation_step1 import _auth_headers, _create_confirmed_session


client = TestClient(app)


def test_supervisor_is_on_by_default_and_can_fall_back(monkeypatch) -> None:
    assert settings.V3_SUPERVISOR_ENABLED is True
    monkeypatch.setattr(settings, "V3_SUPERVISOR_ENABLED", False)
    assert phase_status("evaluating", ok=False, event_type="evaluation_failed", fallback="evaluating") == "evaluating"


def test_supervisor_on_does_not_return_active(monkeypatch) -> None:
    monkeypatch.setattr(settings, "V3_SUPERVISOR_ENABLED", True)
    assert phase_status("evaluating", ok=False, event_type="evaluation_failed", fallback="completed") == "evaluating"
    assert phase_status("plan_confirmed", ok=True, event_type="interview_activated", fallback="active") == "active"


def test_difficulty_hint_keeps_the_rule_action(monkeypatch) -> None:
    monkeypatch.setattr(settings, "V3_DIFFICULTY_HINT_ENABLED", True)
    decision = _annotate_difficulty(
        {"action": "probe"},
        topic={"expected_signals": ["个人贡献"]},
        runtime_state={"current_topic_probe_count": 0},
        memory_context=None,
    )
    assert decision["action"] == "probe"
    assert decision["difficulty_suggestion"] == "decrease_difficulty"


def test_redaction_flag_cleans_log_and_filename(monkeypatch) -> None:
    monkeypatch.setattr(settings, "V3_REDACTION_ENABLED", False)
    assert _serialize_payload("联系 me@example.com") == "联系 me@example.com"
    assert _logged_filename("简历.pdf") == "简历.pdf"
    monkeypatch.setattr(settings, "V3_REDACTION_ENABLED", True)
    assert _serialize_payload("联系 me@example.com 或 13812345678") == "联系 [email] 或 [phone]"
    assert "secret" not in _logged_filename(r"..\secret\简历.pdf")


def test_report_review_closes_when_switch_is_off(monkeypatch) -> None:
    monkeypatch.setattr(settings, "V3_REPORT_HITL_ENABLED", False)
    headers = _auth_headers()
    session_id = _create_confirmed_session(headers)
    response = client.post(
        f"/api/v3/interviews/{session_id}/report-review",
        headers=headers,
        json={"action": "confirm"},
    )
    assert response.status_code == 404


def test_report_review_keeps_scores_and_rejects_the_fourth_edit(monkeypatch) -> None:
    monkeypatch.setattr(settings, "V3_REPORT_HITL_ENABLED", True)
    headers = _auth_headers()
    session_id = _create_confirmed_session(headers)
    client.post(f"/api/interviews/{session_id}/activate", headers=headers)
    finished = client.post(f"/api/interviews/{session_id}/finish", headers=headers)
    assert finished.json()["status"] == "evaluating"

    evaluated = client.post(f"/api/interviews/{session_id}/evaluate", headers=headers)
    assert evaluated.status_code == 200
    payload = evaluated.json()
    assert payload["status"] == "evaluating"
    assert payload["evaluation"]["review_state"] == "pending"
    original_scores = [(item["topic_id"], item["status"], item["score"]) for item in payload["evaluation"]["competencies"]]

    for index in range(3):
        revised = client.post(
            f"/api/v3/interviews/{session_id}/report-review",
            headers=headers,
            json={"action": "revise", "summary": f"修订{index}"},
        )
        assert revised.status_code == 200
        body = revised.json()
        assert body["status"] == "evaluating"
        assert [(item["topic_id"], item["status"], item["score"]) for item in body["evaluation"]["competencies"]] == original_scores
        assert body["evaluation"]["summary"] == f"修订{index}"

    rejected = client.post(
        f"/api/v3/interviews/{session_id}/report-review",
        headers=headers,
        json={"action": "revise", "summary": "第四次"},
    )
    assert rejected.status_code == 409

    confirmed = client.post(
        f"/api/v3/interviews/{session_id}/report-review",
        headers=headers,
        json={"action": "confirm"},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "completed"
    assert [
        (item["topic_id"], item["status"], item["score"])
        for item in confirmed.json()["evaluation"]["competencies"]
    ] == original_scores

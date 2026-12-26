import app.main  # noqa: F401

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.v3.difficulty import suggest_difficulty
from app.v3.evaluation_merge import RevisionLimitError, build_merged_report, revise_narrative
from app.v3.health import detailed_health
from app.v3.redaction import clean_filename, redact_text


client = TestClient(app)


def test_unverified_topic_has_no_score() -> None:
    report = build_merged_report(
        plan_json={
            "topics": [
                {
                    "id": "topic-1",
                    "name": "项目所有权",
                    "dimension": "项目经历",
                    "expected_signals": ["个人贡献"],
                    "focus_points": ["个人贡献"],
                }
            ]
        },
        configuration={"jd_text": ""},
        evaluation_context={"evidence_by_topic": {}, "messages_by_topic": {}},
        runtime_state={"completed_topic_ids": []},
    )
    competency = report["competencies"][0]
    assert competency["status"] == "unverified"
    assert competency["score"] is None


def test_fourth_narrative_revision_is_rejected() -> None:
    report = {"competencies": [{"topic_id": "topic-1", "score": 4}], "revision_count": 0, "narrative": {}}
    for index in range(3):
        report = revise_narrative(report, {"headline": f"修订{index}", "summary": "只改说法"})
    assert report["revision_count"] == 3
    assert report["competencies"][0]["score"] == 4
    try:
        revise_narrative(report, {"headline": "第四次", "summary": "不允许"})
    except RevisionLimitError:
        return
    raise AssertionError("fourth revision was accepted")


def test_difficulty_suggestion_is_stable() -> None:
    first = suggest_difficulty(coverage_ratio=0.2, topic_round=1, probe_count=0)
    second = suggest_difficulty(coverage_ratio=0.2, topic_round=1, probe_count=0)
    assert first == second == "decrease_difficulty"
    assert suggest_difficulty(coverage_ratio=0.9, topic_round=1, probe_count=0) == "increase_difficulty"
    assert suggest_difficulty(coverage_ratio=0.9, topic_round=3, probe_count=0) == "next_topic"


def test_health_without_llm_key_is_degraded(monkeypatch) -> None:
    monkeypatch.setattr(settings, "openai_api_key", "")
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    monkeypatch.setattr(settings, "volcengine_api_key", "")
    monkeypatch.setattr(settings, "deepseek_api_key", "")
    payload = detailed_health()
    assert payload["llm"] == "degraded"
    assert payload["status"] == "degraded"


def test_health_detail_route_is_available_by_default() -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    detail = client.get("/healthz/detail")
    assert detail.status_code == 200
    assert detail.json()["status"] in {"ok", "degraded"}


def test_detail_route_returns_degraded_without_key(monkeypatch) -> None:
    monkeypatch.setattr(settings, "openai_api_key", "")
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    monkeypatch.setattr(settings, "volcengine_api_key", "")
    monkeypatch.setattr(settings, "deepseek_api_key", "")
    mini = FastAPI()

    @mini.get("/healthz/detail")
    def health_detail() -> dict:
        return detailed_health()

    response = TestClient(mini).get("/healthz/detail")
    assert response.status_code == 200
    assert response.json()["status"] == "degraded"


def test_redaction_hides_contact_and_cleans_filename() -> None:
    assert redact_text("联系 me@example.com 或 13812345678") == "联系 [email] 或 [phone]"
    cleaned = clean_filename(r"..\secret\简历 (1).pdf")
    assert cleaned.endswith(".pdf")
    assert "secret" not in cleaned
    assert ".." not in cleaned

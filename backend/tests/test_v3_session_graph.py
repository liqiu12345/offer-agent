import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient
from langgraph.types import Command

from app.core.config import settings
from app.db.store import Store
from app.main import app
from app.v3.checkpointer import SqliteSessionSaver
from app.v3.routes import build_v3_router
from app.v3.session_graph import (
    compile_session_graph,
    compile_session_graph_if_enabled,
    interrupt_value,
    thread_config,
)


client = TestClient(app)


def test_session_graph_stays_uncompiled_when_switch_is_off(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(settings, "V3_SESSION_GRAPH_ENABLED", False)
    with SqliteSessionSaver(tmp_path / "off.db") as saver:
        assert compile_session_graph_if_enabled(saver) is None
    response = client.post("/api/v3/interviews/missing/plan-gate")
    assert response.status_code == 401


def test_enabled_switch_compiles_and_plan_gate_confirms(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(settings, "V3_SESSION_GRAPH_ENABLED", True)
    with SqliteSessionSaver(tmp_path / "on.db") as saver:
        assert compile_session_graph_if_enabled(saver) is not None

    user_id, session_id, headers = _ready_session()
    mini = FastAPI()
    mini.include_router(build_v3_router(tmp_path / "gate.db"), prefix="/api")
    gate = TestClient(mini)

    paused = gate.post(f"/api/v3/interviews/{session_id}/plan-gate", headers=headers)
    assert paused.status_code == 200
    body = paused.json()
    assert body["paused"] is True
    assert body["preview"]["plan_version"] == 1
    assert body["preview"]["generation_meta"]["source"] == "template_fallback"

    confirmed = gate.post(
        f"/api/v3/interviews/{session_id}/plan-gate",
        headers=headers,
        json={"action": "confirm"},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["paused"] is False
    assert confirmed.json()["outcome"] == "confirmed"
    assert Store().get_planning_session(user_id, session_id)["status"] == "plan_confirmed"


def test_plan_confirmation_pauses_resumes_and_survives_reopen(tmp_path) -> None:
    user_id, session_id, _headers = _ready_session()
    path = tmp_path / "checkpoints.db"
    config = thread_config(session_id)

    with SqliteSessionSaver(path) as saver:
        graph = compile_session_graph(saver)
        paused = graph.invoke({"user_id": user_id, "session_id": session_id}, config)

    preview = interrupt_value(paused)
    assert preview is not None
    assert preview["kind"] == "plan_confirmation"
    assert preview["status"] == "plan_ready"
    assert preview["plan_version"] == 1
    assert preview["generation_meta"]["source"] == "template_fallback"
    assert preview["generation_meta"]["degraded"] is True
    assert all("opening_question" not in topic for topic in preview["topics_preview"])

    with SqliteSessionSaver(path) as saver:
        graph = compile_session_graph(saver)
        confirmed = graph.invoke(Command(resume={"action": "confirm"}), config)

    assert interrupt_value(confirmed) is None
    assert confirmed["outcome"] == "confirmed"
    assert confirmed["result"]["status"] == "plan_confirmed"
    detail = Store().get_planning_session(user_id, session_id)
    assert detail["status"] == "plan_confirmed"
    assert detail["confirmed_plan_id"]


def test_third_regeneration_is_rejected_and_plan_stays_ready(tmp_path) -> None:
    user_id, session_id, _headers = _ready_session()
    config = thread_config(session_id)
    strategies = ("align_resume", "increase_technical_depth", "increase_fundamentals")

    with SqliteSessionSaver(tmp_path / "regen.db") as saver:
        graph = compile_session_graph(saver)
        paused = graph.invoke({"user_id": user_id, "session_id": session_id}, config)
        assert interrupt_value(paused)["plan_version"] == 1

        for expected_version, strategy in zip((2, 3), strategies[:2], strict=True):
            paused = graph.invoke(
                Command(resume={"action": "regenerate", "regeneration_strategy": strategy}),
                config,
            )
            preview = interrupt_value(paused)
            assert preview is not None
            assert preview["plan_version"] == expected_version
            assert preview["status"] == "plan_ready"

        rejected = graph.invoke(
            Command(resume={"action": "regenerate", "regeneration_strategy": strategies[2]}),
            config,
        )

    assert interrupt_value(rejected) is None
    assert rejected["outcome"] == "rejected"
    assert rejected["error"]["status_code"] == 429
    detail = Store().get_planning_session(user_id, session_id)
    assert detail["status"] == "plan_ready"
    assert Store().get_latest_plan(session_id)["version"] == 3


def test_report_revision_is_not_available_in_this_slice(tmp_path) -> None:
    user_id, session_id, _headers = _ready_session()
    config = thread_config(session_id)
    with SqliteSessionSaver(tmp_path / "report.db") as saver:
        graph = compile_session_graph(saver)
        graph.invoke({"user_id": user_id, "session_id": session_id}, config)
        rejected = graph.invoke(Command(resume={"action": "revise_report"}), config)

    assert rejected["outcome"] == "rejected"
    assert rejected["error"]["code"] == "REPORT_REVIEW_DISABLED"
    assert Store().get_planning_session(user_id, session_id)["status"] == "plan_ready"


def _ready_session() -> tuple[int, str, dict[str, str]]:
    headers = _auth_headers()
    resume_id = _create_ready_resume(headers)
    response = client.post(
        "/api/interviews",
        headers=headers,
        json={
            "resume_id": resume_id,
            "interview_type": "experienced",
            "target_role": "backend",
            "language": "java",
            "target_level": "intermediate",
            "duration_minutes": 45,
            "focus_topics": ["项目深挖", "系统设计"],
            "jd_text": "",
        },
    )
    assert response.status_code == 200
    user_id = client.get("/api/auth/me", headers=headers).json()["id"]
    return user_id, response.json()["session_id"], headers


def _auth_headers() -> dict[str, str]:
    username = f"v3_{uuid.uuid4().hex[:12]}"
    response = client.post("/api/auth/register", json={"username": username, "password": "password123"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _create_ready_resume(headers: dict[str, str]) -> str:
    user_id = client.get("/api/auth/me", headers=headers).json()["id"]
    resume = Store().create_resume(
        user_id=user_id,
        filename="demo.txt",
        payload={
            "personal_info": "张三，Java 后端开发",
            "highlights": ["项目深挖"],
            "technical_skills": ["Java"],
            "resume_text": "姓名：张三\n熟悉 Java 和后端开发，参与订单系统项目。",
            "work_experience": [{"name": "某科技公司", "detail": "负责订单系统后端开发"}],
            "project_experience": [{"name": "订单系统", "detail": "高并发订单处理"}],
            "model_provider": "openai",
            "model_name": "",
        },
    )
    return resume["id"]

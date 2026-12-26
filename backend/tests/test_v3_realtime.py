import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.security import create_access_token, hash_password
from app.db.store import Store
from app.main import app
from app.v3.realtime.replay import replay_since
from app.v3.realtime.routes import build_realtime_router


client = TestClient(app)


def test_replay_returns_only_newer_messages() -> None:
    messages = [
        {"id": "m1", "seq": 1, "role": "assistant", "kind": "question", "content": "第一题"},
        {"id": "m2", "seq": 2, "role": "user", "kind": "answer", "content": "我的回答"},
        {"id": "m3", "seq": 3, "role": "assistant", "kind": "follow_up", "content": "再问一层"},
    ]
    payload = replay_since(messages, 1)
    assert payload["type"] == "STREAM"
    assert [item["seq"] for item in payload["messages"]] == [2, 3]
    assert payload["snapshot"]["latest_seq"] == 3
    assert payload["last_seq"] == 3


def test_realtime_route_is_mounted_by_default() -> None:
    paths = _route_paths(app.routes)
    assert any(path.endswith("/v3/realtime") for path in paths)
    assert any(path.endswith("/reply/stream") for path in paths)


def _route_paths(routes) -> list[str]:
    found: list[str] = []
    for route in routes:
        path = getattr(route, "path", "")
        if path:
            found.append(path)
        children = getattr(route, "routes", None)
        if children:
            found.extend(_route_paths(children))
        original = getattr(route, "original_router", None)
        if original is not None:
            found.extend(_route_paths(original.routes))
    return found


def test_websocket_resume_replays_missing_messages() -> None:
    store = Store()
    username = f"ws_{uuid.uuid4().hex[:8]}"
    user = store.create_user(username, hash_password("password123"), 5)
    session = store.create_planning_session(
        user_id=user["id"],
        title="websocket",
        target_role="backend",
        resume_id="resume-test",
        configuration={"resume_id": "resume-test", "duration_minutes": 45},
    )
    store.create_message(session_id=session["id"], role="assistant", kind="question", content="开场", meta={})
    store.create_message(session_id=session["id"], role="user", kind="answer", content="已落库的回答", meta={})
    token = create_access_token({"sub": str(user["id"])})

    mini = FastAPI()
    mini.include_router(build_realtime_router(), prefix="/api")
    socket_client = TestClient(mini)
    with socket_client.websocket_connect(f"/api/v3/realtime?token={token}") as websocket:
        websocket.send_json({"type": "RESUME", "session_id": session["id"], "last_seq": 1})
        payload = websocket.receive_json()
        assert payload["type"] == "STREAM"
        assert [item["content"] for item in payload["messages"]] == ["已落库的回答"]
        websocket.send_json({"type": "HEARTBEAT", "session_id": session["id"]})
        heartbeat = websocket.receive_json()
        assert heartbeat["type"] == "ACK"
        assert heartbeat["last_seq"] == 2
        websocket.send_json({"type": "INTERRUPT", "session_id": session["id"]})
        interrupt = websocket.receive_json()
        assert interrupt["accepted"] is False
        assert interrupt["reason"] == "not_supported"

"""V3 WebSocket。SSE 回复回放仍走原来的接口。"""

from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.security import decode_access_token
from app.db.store import Store
from app.v3.realtime.replay import ack, replay_since


def build_realtime_router() -> APIRouter:
    router = APIRouter(tags=["v3-realtime"])
    store = Store()

    @router.websocket("/v3/realtime")
    async def realtime(websocket: WebSocket) -> None:
        await websocket.accept()
        token = websocket.query_params.get("token", "")
        try:
            user_id = int(decode_access_token(token)["sub"])
        except Exception:
            await websocket.send_json(ack(0, accepted=False, reason="unauthorized"))
            await websocket.close(code=4401)
            return
        if store.get_user_by_id(user_id) is None:
            await websocket.send_json(ack(0, accepted=False, reason="unauthorized"))
            await websocket.close(code=4401)
            return

        try:
            while True:
                incoming = await websocket.receive_json()
                event_type = str(incoming.get("type") or "")
                session_id = str(incoming.get("session_id") or "")
                if event_type == "HEARTBEAT":
                    await websocket.send_json(ack(_latest_seq(store, user_id, session_id)))
                    continue
                if event_type == "INTERRUPT":
                    await websocket.send_json(ack(_latest_seq(store, user_id, session_id), accepted=False, reason="not_supported"))
                    continue
                if event_type != "RESUME":
                    await websocket.send_json(ack(0, accepted=False, reason="unknown_event"))
                    continue
                if store.get_interview_session_record(user_id, session_id) is None:
                    await websocket.send_json(ack(0, accepted=False, reason="session_not_found"))
                    continue
                last_seq = int(incoming.get("last_seq") or 0)
                messages = store.list_messages(session_id)
                await websocket.send_json(replay_since(messages, last_seq))
        except WebSocketDisconnect:
            return

    return router


def _latest_seq(store: Store, user_id: int, session_id: str) -> int:
    if not session_id or store.get_interview_session_record(user_id, session_id) is None:
        return 0
    messages = store.list_messages(session_id)
    if not messages:
        return 0
    return int(messages[-1]["seq"])

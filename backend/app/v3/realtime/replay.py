"""按 messages.seq 补齐断线后的缺口。不取消正在生成的回答。"""

from __future__ import annotations

from typing import Any


EVENT_TYPES = ("STREAM", "INTERRUPT", "RESUME", "HEARTBEAT", "ACK")


def replay_since(messages: list[dict[str, Any]], last_seq: int) -> dict[str, Any]:
    ordered = sorted(messages, key=lambda item: int(item["seq"]))
    missed = [item for item in ordered if int(item["seq"]) > int(last_seq)]
    latest = int(ordered[-1]["seq"]) if ordered else 0
    return {
        "type": "STREAM",
        "last_seq": latest,
        "messages": [
            {
                "id": item["id"],
                "seq": int(item["seq"]),
                "role": item["role"],
                "kind": item["kind"],
                "content": item["content"],
            }
            for item in missed
        ],
        "snapshot": {"message_count": len(ordered), "latest_seq": latest},
    }


def ack(last_seq: int, *, accepted: bool = True, reason: str = "") -> dict[str, Any]:
    payload: dict[str, Any] = {"type": "ACK", "last_seq": last_seq, "accepted": accepted}
    if reason:
        payload["reason"] = reason
    return payload

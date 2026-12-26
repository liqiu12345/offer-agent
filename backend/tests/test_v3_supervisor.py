import app.main  # noqa: F401  先完成应用导入，避免评测补丁碰到未初始化的评估模块

import pytest

from app.v3.envelope import EnvelopeError, make_envelope
from app.v3.supervisor import route


def test_unknown_target_is_rejected() -> None:
    with pytest.raises(EnvelopeError):
        make_envelope(sender="supervisor", target="fact_check", event_type="start", status="active")


def test_evaluation_failure_stays_evaluating() -> None:
    envelope = route("evaluating", ok=False, event_type="evaluation_failed")
    assert envelope["to"] == "evaluating"
    assert envelope["status"] == "evaluating"
    assert envelope["status"] != "active"


def test_confirmed_plan_routes_to_interview() -> None:
    envelope = route("plan_confirmed", ok=True, event_type="activate")
    assert envelope["to"] == "interview"
    assert envelope["status"] == "active"
    assert envelope["from"] == "supervisor"

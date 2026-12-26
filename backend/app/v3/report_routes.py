"""报告确认。开关关闭时这个入口直接拒绝，评估成功路径仍直接完成。"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.errors import ErrorCode, raise_app_error
from app.services.interview_evaluation_service import InterviewEvaluationService


class ReportReviewRequest(BaseModel):
    action: Literal["revise", "confirm"]
    headline: str = ""
    summary: str = Field(default="", max_length=2000)


def build_report_router() -> APIRouter:
    router = APIRouter(prefix="/v3/interviews", tags=["v3-report"])
    service = InterviewEvaluationService()

    @router.post("/{session_id}/report-review")
    def report_review(
        session_id: str,
        request: ReportReviewRequest,
        current_user: dict = Depends(get_current_user),
    ) -> dict:
        if not settings.V3_REPORT_HITL_ENABLED:
            raise_app_error(404, ErrorCode.INTERVIEW_CONFIG_INVALID, "报告修订未开启")
        return service.review_report(
            current_user["id"],
            session_id,
            action=request.action,
            headline=request.headline,
            summary=request.summary,
        )

    return router

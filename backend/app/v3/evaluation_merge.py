"""把现有能力项、JD 和练习建议拼成一份报告。修订只改叙事。"""

from __future__ import annotations

from typing import Any

from app.services.interview_evaluation.competencies import derive_competencies
from app.services.interview_evaluation.jd_match import build_jd_match
from app.services.interview_evaluation.practice_recommendations import build_practice_recommendations


MAX_NARRATIVE_REVISIONS = 3


class RevisionLimitError(RuntimeError):
    pass


def build_merged_report(
    *,
    plan_json: dict[str, Any],
    configuration: dict[str, Any],
    evaluation_context: dict[str, Any],
    runtime_state: dict[str, Any],
    narrative: dict[str, str] | None = None,
) -> dict[str, Any]:
    competencies = derive_competencies(
        plan_json=plan_json,
        evaluation_context=evaluation_context,
        runtime_state=runtime_state,
    )
    return {
        "competencies": competencies,
        "jd_match": build_jd_match(
            configuration=configuration,
            plan_json=plan_json,
            evaluation_context=evaluation_context,
            competencies=competencies,
        ),
        "practice_recommendations": build_practice_recommendations(
            plan_json=plan_json,
            competencies=competencies,
            question_reviews=[],
        ),
        "narrative": {
            "headline": (narrative or {}).get("headline", ""),
            "summary": (narrative or {}).get("summary", ""),
        },
        "revision_count": 0,
    }


def revise_narrative(report: dict[str, Any], narrative: dict[str, str]) -> dict[str, Any]:
    count = int(report.get("revision_count") or 0)
    if count >= MAX_NARRATIVE_REVISIONS:
        raise RevisionLimitError("报告叙事最多修订 3 次")
    previous = report.get("narrative") if isinstance(report.get("narrative"), dict) else {}
    narrative_body = {
        "headline": narrative.get("headline", previous.get("headline", "")),
        "summary": narrative.get("summary", previous.get("summary", "")),
    }
    revised = {
        **report,
        "competencies": report.get("competencies") or [],
        "narrative": narrative_body,
        "revision_count": count + 1,
    }
    if "summary" in report and narrative.get("summary"):
        revised["summary"] = narrative["summary"]
    review = report.get("candidate_review")
    if isinstance(review, dict):
        copied = dict(review)
        if narrative.get("summary"):
            copied["summary"] = narrative["summary"]
        if narrative.get("headline") and "headline" in copied:
            copied["headline"] = narrative["headline"]
        revised["candidate_review"] = copied
    if narrative.get("practice_note") and isinstance(report.get("practice_recommendations"), list):
        revised["practice_recommendations"] = [
            {**item, "reason": narrative["practice_note"]} if isinstance(item, dict) else item
            for item in report["practice_recommendations"]
        ]
    return revised

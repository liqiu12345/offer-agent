"""规划、面试、评估各自可调用的最小工具。包装层转调现有函数。"""

from __future__ import annotations

from typing import Any

from app.rag.bm25 import BM25Index
from app.rag.schemas import RetrievedChunk
from app.services.interview.boundaries import evaluate_forced_action
from app.services.interview.memory.project import project_evaluation_memory
from app.v3.tools.guard import tool_guard


PLANNING = "planning"
INTERVIEW = "interview"
EVALUATION = "evaluation"


@tool_guard(allowed_workers=(PLANNING,))
def search_planning_chunks(chunks: list[RetrievedChunk], query: str, *, limit: int = 4) -> list[RetrievedChunk]:
    return BM25Index(chunks).search(query, limit)


@tool_guard(allowed_workers=(INTERVIEW,))
def evaluate_reply_boundary(**kwargs: Any):
    return evaluate_forced_action(**kwargs)


@tool_guard(allowed_workers=(INTERVIEW, EVALUATION))
def read_memory_projection(*, plan_json: dict[str, Any], working_memory: dict[str, Any]) -> dict[str, Any]:
    return project_evaluation_memory(plan_json=plan_json, working_memory=working_memory)


@tool_guard(allowed_workers=(PLANNING,))
def write_plan_body(plan_json: dict[str, Any]) -> dict[str, Any]:
    return {"accepted": True, "topic_count": len(plan_json.get("topics") or [])}

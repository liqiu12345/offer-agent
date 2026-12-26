from app.rag.schemas import RetrievedChunk
from app.v3.tools.guard import ToolPermissionError
from app.v3.tools.registry import (
    EVALUATION,
    INTERVIEW,
    PLANNING,
    search_planning_chunks,
    write_plan_body,
)


def test_planning_search_returns_fake_corpus_hit() -> None:
    chunks = [
        RetrievedChunk(
            id="q1",
            role_slug="backend_engineer",
            role_name="后端开发工程师",
            doc_type="questions",
            section_title="缓存",
            content="Redis 缓存击穿与过期策略",
            source_path="fake/questions.md",
        )
    ]
    hits = search_planning_chunks(chunks, "Redis 缓存", worker=PLANNING, limit=2)
    assert [item.id for item in hits] == ["q1"]


def test_interview_worker_cannot_search_planning_corpus() -> None:
    try:
        search_planning_chunks([], "Redis", worker=INTERVIEW)
    except ToolPermissionError as exc:
        assert exc.worker == INTERVIEW
        assert exc.tool == "search_planning_chunks"
    else:
        raise AssertionError("interview worker was allowed to search")


def test_evaluation_worker_cannot_write_plan_body() -> None:
    try:
        write_plan_body({"topics": [{"id": "topic-1"}]}, worker=EVALUATION)
    except ToolPermissionError as exc:
        assert exc.worker == EVALUATION
        assert exc.tool == "write_plan_body"
        assert PLANNING in exc.allowed_workers
    else:
        raise AssertionError("evaluation worker was allowed to write a plan")

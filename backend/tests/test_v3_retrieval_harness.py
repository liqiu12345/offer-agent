import app.main  # noqa: F401  先完成应用导入，避免评测补丁碰到未初始化的评估模块

from app.rag.embeddings import DeterministicEmbeddingService
from app.rag.eval import EvalCase
from app.rag.schemas import RetrievedChunk
from app.v3.eval.retrieval_harness import run_retrieval_harness, upload_failure_dataset


def _chunk(chunk_id: str, content: str) -> RetrievedChunk:
    return RetrievedChunk(
        id=chunk_id,
        role_slug="backend_engineer",
        role_name="后端开发工程师",
        doc_type="skills",
        section_title=content[:20],
        content=content,
        source_path="fixture/backend.md",
    )


def test_fixed_corpus_records_hit_rate_and_misses(tmp_path) -> None:
    chunks = [_chunk("redis", "Redis 缓存击穿时要加互斥锁")]
    cases = [
        EvalCase(query="Redis 缓存", role_slug="backend_engineer", keywords=("Redis",)),
        EvalCase(query="不存在的冷门词", role_slug="backend_engineer", keywords=("冷门词",)),
    ]
    failure_path = tmp_path / "failure_samples.json"
    report = run_retrieval_harness(chunks, cases, DeterministicEmbeddingService(256), failure_path=failure_path)

    assert report["queries"] == 2
    assert report["hit_rate"] == 0.5
    assert report["failure_count"] == 1
    payload = failure_path.read_text(encoding="utf-8")
    assert "不存在的冷门词" in payload
    assert '"query"' in payload


def test_upload_is_skipped_without_api_key() -> None:
    result = upload_failure_dataset(
        [{"query": "不存在的冷门词", "role_slug": "backend_engineer", "keywords": ["冷门词"], "hit_ids": []}],
        api_key="",
        dataset_name="offer-agent-retrieval-failures",
    )
    assert result["uploaded"] is False
    assert result["reason"] == "missing_api_key"

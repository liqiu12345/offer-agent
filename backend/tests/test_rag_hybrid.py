from __future__ import annotations

import app.main  # noqa: F401  先完成应用导入，避免评测补丁碰到未初始化的评估模块

from app.rag.bm25 import BM25Index
from app.rag.embeddings import DeterministicEmbeddingService
from app.rag.eval import EvalCase, evaluate_retrieval, in_memory_retrieve
from app.rag.question_parser import parse_question_bank, question_content_hash
from app.rag.rerank import rerank_chunks
from app.rag.rrf import reciprocal_rank_fusion
from app.rag.schemas import RetrievedChunk
from app.rag.service import PlanningRAGService


def _chunk(chunk_id: str, content: str, *, corpus: str = "role") -> RetrievedChunk:
    return RetrievedChunk(
        id=chunk_id,
        role_slug="backend_engineer",
        role_name="后端开发工程师",
        doc_type="question_bank" if corpus == "question_bank" else "skills",
        section_title=content[:20],
        content=content,
        source_path="roles/backend_engineer.md",
        corpus=corpus,
    )


def test_rrf_promotes_document_found_by_both_channels() -> None:
    shared = _chunk("shared", "Redis 缓存")
    vector_only = _chunk("vector", "向量独占")
    lexical_only = _chunk("lexical", "关键词独占")
    fused = reciprocal_rank_fusion([[vector_only, shared], [lexical_only, shared]], top_k=3, k=60)
    assert fused[0].id == "shared"


def test_bm25_ranks_keyword_match_first() -> None:
    chunks = [
        _chunk("redis", "Redis 缓存击穿时要加互斥锁"),
        _chunk("ui", "组件状态管理与渲染性能"),
    ]
    hits = BM25Index(chunks).search("Redis 缓存", 2)
    assert hits[0].id == "redis"


def test_question_parser_keeps_answers_and_hashes_normalized_text() -> None:
    items = parse_question_bank("题目：Redis 如何避免击穿\n参考答案：互斥锁\n\n题目：如何排查慢查询\n答：看执行计划")
    assert len(items) == 2
    assert items[0]["reference_answer"] == "互斥锁"
    assert question_content_hash(" Redis   如何避免击穿 ") == question_content_hash("redis 如何避免击穿")


def test_llm_rerank_falls_back_when_model_fails() -> None:
    chunks = [_chunk("a", "甲"), _chunk("b", "乙")]
    ordered = rerank_chunks("查询", chunks, strategy="llm")
    assert [item.id for item in ordered] == ["a", "b"]


def test_planning_hybrid_injects_reference_question(monkeypatch) -> None:
    monkeypatch.setattr("app.core.config.settings.rag_enabled", True)
    monkeypatch.setattr("app.core.config.settings.rag_reranker", "none")
    monkeypatch.setattr("app.core.config.settings.rag_top_k", 3)
    monkeypatch.setattr("app.core.config.settings.rag_candidate_k", 4)
    lexical = [
        _chunk("skills", "理解 Redis 在缓存和持久化中的用法"),
        _chunk("qb-1", "题目：Redis 缓存击穿怎么处理", corpus="question_bank"),
    ]
    monkeypatch.setattr("app.rag.service.load_planning_corpus", lambda *_args, **_kwargs: lexical)

    class FakeStore:
        def search(self, **_kwargs):
            return [lexical[0]]

    class FakeEmbedder:
        dimension = 4

        def embed_query(self, _text: str) -> list[float]:
            return [1.0, 0.0, 0.0, 0.0]

    monkeypatch.setattr("app.rag.service.MilvusLiteStore", lambda: FakeStore())
    monkeypatch.setattr("app.rag.service.create_embedding_service", lambda: FakeEmbedder())

    result = PlanningRAGService().retrieve_for_planning(
        target_role="后端开发工程师",
        job_title="后端开发工程师",
        language="Java",
        difficulty_level="进阶",
        technical_skills=["Redis"],
        highlights=[],
        resume_text="做过 Redis 缓存",
        user_id=1,
    )
    assert "Redis" in result.context
    assert "参考题" in result.context
    assert any(item.corpus == "question_bank" for item in result.sources)


def test_retrieval_eval_reports_hit_rate_and_coverage() -> None:
    chunks = [
        _chunk("skills", "理解 Redis、消息队列和慢查询排查"),
        _chunk("qb-redis", "题目：Redis 缓存击穿怎么处理", corpus="question_bank"),
    ]
    metrics = evaluate_retrieval(
        chunks,
        [EvalCase(query="Redis 缓存击穿", role_slug="backend_engineer", keywords=("Redis",))],
        DeterministicEmbeddingService(32),
        top_k=2,
    )
    assert metrics["hit_rate"] == 1.0
    assert metrics["question_bank_coverage"] == 1.0
    assert in_memory_retrieve(chunks, "Redis", DeterministicEmbeddingService(32), top_k=2)

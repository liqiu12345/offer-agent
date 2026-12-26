"""离线检索评测：命中率与题库覆盖率。不走在线面试链路。"""
from __future__ import annotations

from dataclasses import dataclass

from app.rag.bm25 import BM25Index
from app.rag.embeddings import EmbeddingService
from app.rag.rrf import reciprocal_rank_fusion
from app.rag.schemas import RetrievedChunk


@dataclass(frozen=True)
class EvalCase:
    query: str
    role_slug: str
    keywords: tuple[str, ...]


def in_memory_retrieve(
    chunks: list[RetrievedChunk],
    query: str,
    embedder: EmbeddingService,
    *,
    top_k: int = 4,
    candidate_k: int = 8,
    rrf_k: int = 60,
) -> list[RetrievedChunk]:
    scoped = list(chunks)
    if not scoped:
        return []
    vectors = embedder.embed_documents([item.content for item in scoped])
    query_vector = embedder.embed_query(query)
    ranked = sorted(
        (
            (_cosine(query_vector, vector), index)
            for index, vector in enumerate(vectors)
        ),
        key=lambda item: item[0],
        reverse=True,
    )
    vector_hits = [
        _with_score(scoped[index], score)
        for score, index in ranked[:candidate_k]
        if score > 0
    ]
    lexical_hits = BM25Index(scoped).search(query, candidate_k)
    return reciprocal_rank_fusion([vector_hits, lexical_hits], top_k=top_k, k=rrf_k)


def evaluate_retrieval(
    chunks: list[RetrievedChunk],
    cases: list[EvalCase],
    embedder: EmbeddingService,
    *,
    top_k: int = 4,
) -> dict[str, float | int]:
    if not cases:
        return {"queries": 0, "hit_rate": 0.0, "question_bank_coverage": 0.0}
    hits = 0
    seen_question_ids: set[str] = set()
    bank_ids = {item.id for item in chunks if item.corpus == "question_bank"}
    for case in cases:
        role_chunks = [item for item in chunks if item.role_slug == case.role_slug]
        results = in_memory_retrieve(role_chunks, case.query, embedder, top_k=top_k)
        blob = "\n".join(item.content for item in results)
        if any(keyword in blob for keyword in case.keywords):
            hits += 1
        for item in results:
            if item.corpus == "question_bank":
                seen_question_ids.add(item.id)
    coverage = (len(seen_question_ids) / len(bank_ids)) if bank_ids else 0.0
    return {
        "queries": len(cases),
        "hit_rate": hits / len(cases),
        "question_bank_coverage": coverage,
    }


def _cosine(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=False))


def _with_score(chunk: RetrievedChunk, score: float) -> RetrievedChunk:
    from dataclasses import replace

    return replace(chunk, score=score)

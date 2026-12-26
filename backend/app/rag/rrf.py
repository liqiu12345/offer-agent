"""Reciprocal Rank Fusion。向量分和 BM25 分量纲不同，只比较名次。"""
from __future__ import annotations

from dataclasses import replace

from app.rag.schemas import RetrievedChunk


def reciprocal_rank_fusion(
    ranked_lists: list[list[RetrievedChunk]],
    *,
    top_k: int,
    k: int = 60,
) -> list[RetrievedChunk]:
    if top_k <= 0:
        return []
    scores: dict[str, float] = {}
    docs: dict[str, RetrievedChunk] = {}
    for results in ranked_lists:
        if not results:
            continue
        for rank, doc in enumerate(results):
            scores[doc.id] = scores.get(doc.id, 0.0) + 1.0 / (k + rank + 1)
            docs[doc.id] = doc
    ordered = sorted(scores, key=lambda doc_id: scores[doc_id], reverse=True)[:top_k]
    return [replace(docs[doc_id], score=scores[doc_id]) for doc_id in ordered]

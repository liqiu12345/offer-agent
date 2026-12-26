"""检索 LRU 与熔断计数。融合仍调用现有 RRF，不另写一套排序。"""

from __future__ import annotations

import hashlib
import logging
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Callable

from app.core.config import settings


logger = logging.getLogger("uvicorn.error")

VECTOR = "vector"
BM25 = "bm25"
_LOCK = threading.Lock()
_guard: "RetrievalGuard | None" = None


@dataclass
class RetrievalGuard:
    cache_size: int = 32
    failure_threshold: int = 3
    counts: dict[str, int] = field(default_factory=lambda: {"vector_down": 0, "bm25_down": 0, "both_down": 0})
    _cache: OrderedDict[tuple[Any, ...], list[Any]] = field(default_factory=OrderedDict)
    _consecutive: dict[str, int] = field(default_factory=lambda: {VECTOR: 0, BM25: 0})

    def cache_key(self, *, role_slug: str, user_id: int | None, query: str) -> tuple[Any, ...]:
        digest = hashlib.sha256((query or "").encode("utf-8")).hexdigest()[:16]
        return (role_slug, 0 if user_id is None else int(user_id), digest)

    def get(self, key: tuple[Any, ...]) -> list[Any] | None:
        with _LOCK:
            if key not in self._cache:
                return None
            self._cache.move_to_end(key)
            return list(self._cache[key])

    def put(self, key: tuple[Any, ...], hits: list[Any]) -> None:
        if self.cache_size <= 0:
            return
        with _LOCK:
            self._cache[key] = list(hits)
            self._cache.move_to_end(key)
            while len(self._cache) > self.cache_size:
                self._cache.popitem(last=False)

    def invalidate(self, *, user_id: int | None = None) -> None:
        with _LOCK:
            if user_id is None:
                self._cache.clear()
                return
            owner = int(user_id)
            for key in [item for item in self._cache if item[1] == owner]:
                del self._cache[key]

    def lane_open(self, lane: str) -> bool:
        return self.failure_threshold > 0 and self._consecutive[lane] >= self.failure_threshold

    def record(self, lane: str, *, failed: bool) -> None:
        if failed:
            self._consecutive[lane] += 1
            self.counts[f"{lane}_down"] += 1
            return
        self._consecutive[lane] = 0

    def record_both(self) -> None:
        self.counts["both_down"] += 1


@dataclass
class GuardedHits:
    hits: list[Any]
    fault: str
    from_cache: bool


def guarded_search(
    guard: RetrievalGuard,
    *,
    query: str,
    role_slug: str,
    user_id: int | None,
    vector_search: Callable[[], list[Any]],
    bm25_search: Callable[[], list[Any]],
    fuse: Callable[[list[Any], list[Any]], list[Any]],
) -> GuardedHits:
    key = guard.cache_key(role_slug=role_slug, user_id=user_id, query=query)
    cached = guard.get(key)
    if cached is not None:
        return GuardedHits(hits=cached, fault="ok", from_cache=True)

    vector_hits, vector_fault = _run_lane(guard, VECTOR, vector_search)
    bm25_hits, bm25_fault = _run_lane(guard, BM25, bm25_search)
    fault = _fault_name(vector_fault, bm25_fault)
    if fault == "both_down":
        guard.record_both()
        logger.warning("Planning retrieval both lanes down: role=%s", role_slug)
        return GuardedHits(hits=[], fault=fault, from_cache=False)

    hits = fuse(vector_hits, bm25_hits)
    guard.put(key, hits)
    return GuardedHits(hits=hits, fault=fault, from_cache=False)


def run_guarded_hybrid(*, query: str, role_slug: str, user_id: int | None) -> list[Any]:
    from app.rag.corpus import load_planning_corpus
    from app.rag.embeddings import create_embedding_service
    from app.rag.milvus_store import MilvusLiteStore
    from app.rag.rerank import rerank_chunks
    from app.rag.rrf import reciprocal_rank_fusion

    candidate_k = max(settings.rag_top_k, settings.rag_candidate_k)
    corpus = load_planning_corpus(role_slug, user_id)

    def vector_search() -> list[Any]:
        query_vector = create_embedding_service().embed_query(query)
        return MilvusLiteStore().search(
            query_vector=query_vector,
            role_slug=role_slug,
            limit=candidate_k,
            user_id=user_id,
        )

    def bm25_search() -> list[Any]:
        from app.v3.tools.registry import PLANNING, search_planning_chunks

        return search_planning_chunks(corpus, query, limit=candidate_k, worker=PLANNING)

    def fuse(vector_hits: list[Any], lexical_hits: list[Any]) -> list[Any]:
        fused = reciprocal_rank_fusion(
            [vector_hits, lexical_hits],
            top_k=candidate_k,
            k=max(1, settings.rag_rrf_k),
        )
        return rerank_chunks(query, fused, strategy=settings.rag_reranker)[: settings.rag_top_k]

    return guarded_search(
        get_guard(),
        query=query,
        role_slug=role_slug,
        user_id=user_id,
        vector_search=vector_search,
        bm25_search=bm25_search,
        fuse=fuse,
    ).hits


def invalidate_retrieval_cache(*, user_id: int | None = None) -> None:
    if not settings.V3_RETRIEVAL_GUARD_ENABLED:
        return
    get_guard().invalidate(user_id=user_id)


def get_guard() -> RetrievalGuard:
    global _guard
    with _LOCK:
        if _guard is None:
            _guard = RetrievalGuard(
                cache_size=settings.V3_RETRIEVAL_CACHE_SIZE,
                failure_threshold=settings.V3_RETRIEVAL_BREAKER_THRESHOLD,
            )
        return _guard


def reset_retrieval_guard() -> None:
    global _guard
    with _LOCK:
        _guard = None


def _run_lane(guard: RetrievalGuard, lane: str, search: Callable[[], list[Any]]) -> tuple[list[Any], str]:
    if guard.lane_open(lane):
        return [], "open"
    try:
        hits = search()
    except Exception:
        guard.record(lane, failed=True)
        logger.exception("Planning retrieval lane failed: lane=%s", lane)
        return [], "down"
    guard.record(lane, failed=False)
    return hits, "ok"


def _fault_name(vector_fault: str, bm25_fault: str) -> str:
    vector_down = vector_fault in {"down", "open"}
    bm25_down = bm25_fault in {"down", "open"}
    if vector_down and bm25_down:
        return "both_down"
    if vector_down:
        return "vector_down"
    if bm25_down:
        return "bm25_down"
    return "ok"

import app.main  # noqa: F401

from app.core.config import settings
from app.v3.retrieval_guard import RetrievalGuard, guarded_search, invalidate_retrieval_cache, reset_retrieval_guard


def _guard() -> RetrievalGuard:
    return RetrievalGuard(cache_size=2, failure_threshold=2)


def test_vector_failure_keeps_bm25_hits() -> None:
    def vector_search() -> list[str]:
        raise RuntimeError("vector down")

    result = guarded_search(
        _guard(),
        query="Redis 缓存",
        role_slug="backend_engineer",
        user_id=7,
        vector_search=vector_search,
        bm25_search=lambda: ["bm25-hit"],
        fuse=lambda vector_hits, lexical_hits: lexical_hits,
    )
    assert result.hits == ["bm25-hit"]
    assert result.fault == "vector_down"


def _raise(message: str):
    def search() -> list[str]:
        raise RuntimeError(message)

    return search


def test_both_lanes_down_return_empty() -> None:
    guard = _guard()
    result = guarded_search(
        guard,
        query="Redis 缓存",
        role_slug="backend_engineer",
        user_id=7,
        vector_search=_raise("vector"),
        bm25_search=_raise("bm25"),
        fuse=lambda vector_hits, lexical_hits: vector_hits + lexical_hits,
    )
    assert result.hits == []
    assert result.fault == "both_down"
    assert guard.counts["both_down"] == 1
    assert guard.counts["vector_down"] == 1
    assert guard.counts["bm25_down"] == 1


def test_open_circuit_skips_vector_calls() -> None:
    guard = _guard()
    calls = {"vector": 0}

    def vector_search() -> list[str]:
        calls["vector"] += 1
        raise RuntimeError("vector down")

    for _ in range(2):
        guarded_search(
            guard,
            query=f"query-{calls['vector']}",
            role_slug="backend_engineer",
            user_id=7,
            vector_search=vector_search,
            bm25_search=lambda: ["bm25-hit"],
            fuse=lambda vector_hits, lexical_hits: lexical_hits,
        )
    guarded_search(
        guard,
        query="third",
        role_slug="backend_engineer",
        user_id=7,
        vector_search=vector_search,
        bm25_search=lambda: ["bm25-hit"],
        fuse=lambda vector_hits, lexical_hits: lexical_hits,
    )
    assert calls["vector"] == 2
    assert guard.counts["vector_down"] == 2


def test_lru_reuses_result_until_invalidated() -> None:
    guard = _guard()
    calls = {"n": 0}

    def bm25_search() -> list[str]:
        calls["n"] += 1
        return [f"hit-{calls['n']}"]

    kwargs = {
        "query": "同一题",
        "role_slug": "backend_engineer",
        "user_id": 7,
        "vector_search": lambda: ["vector"],
        "bm25_search": bm25_search,
        "fuse": lambda vector_hits, lexical_hits: lexical_hits,
    }
    first = guarded_search(guard, **kwargs)
    second = guarded_search(guard, **kwargs)
    assert first.hits == second.hits == ["hit-1"]
    assert second.from_cache is True
    assert calls["n"] == 1
    guard.invalidate(user_id=7)
    third = guarded_search(guard, **kwargs)
    assert third.from_cache is False
    assert calls["n"] == 2


def test_cache_invalidate_is_noop_when_flag_off(monkeypatch) -> None:
    monkeypatch.setattr(settings, "V3_RETRIEVAL_GUARD_ENABLED", False)
    reset_retrieval_guard()
    invalidate_retrieval_cache(user_id=7)
    assert settings.V3_RETRIEVAL_GUARD_ENABLED is False

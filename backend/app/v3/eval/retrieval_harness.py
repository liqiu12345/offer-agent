"""检索回归。复用现有命中率计算，另把未命中查询写成失败样本。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.rag.embeddings import EmbeddingService
from app.rag.eval import EvalCase, evaluate_retrieval, in_memory_retrieve
from app.rag.schemas import RetrievedChunk


def collect_failures(
    chunks: list[RetrievedChunk],
    cases: list[EvalCase],
    embedder: EmbeddingService,
    *,
    top_k: int = 4,
) -> list[dict[str, Any]]:
    failures: list[dict[str, Any]] = []
    for case in cases:
        role_chunks = [item for item in chunks if item.role_slug == case.role_slug]
        results = in_memory_retrieve(role_chunks, case.query, embedder, top_k=top_k)
        blob = "\n".join(item.content for item in results)
        if any(keyword in blob for keyword in case.keywords):
            continue
        failures.append(
            {
                "query": case.query,
                "role_slug": case.role_slug,
                "keywords": list(case.keywords),
                "hit_ids": [item.id for item in results],
            }
        )
    return failures


def write_failure_samples(path: Path, failures: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(failures, ensure_ascii=False, indent=2), encoding="utf-8")


def run_retrieval_harness(
    chunks: list[RetrievedChunk],
    cases: list[EvalCase],
    embedder: EmbeddingService,
    *,
    failure_path: Path,
    top_k: int = 4,
) -> dict[str, Any]:
    metrics = evaluate_retrieval(chunks, cases, embedder, top_k=top_k)
    failures = collect_failures(chunks, cases, embedder, top_k=top_k)
    write_failure_samples(failure_path, failures)
    return {**metrics, "failure_count": len(failures), "failure_path": str(failure_path)}


def upload_failure_dataset(failures: list[dict[str, Any]], *, api_key: str, dataset_name: str) -> dict[str, Any]:
    if not api_key.strip():
        return {"uploaded": False, "reason": "missing_api_key", "count": len(failures)}
    from langsmith import Client

    client = Client(api_key=api_key)
    dataset = client.create_dataset(dataset_name)
    if failures:
        client.create_examples(
            inputs=[{"query": item["query"], "role_slug": item["role_slug"]} for item in failures],
            outputs=[{"keywords": item["keywords"], "hit_ids": item["hit_ids"]} for item in failures],
            dataset_id=dataset.id,
        )
    return {"uploaded": True, "count": len(failures), "dataset": dataset_name}

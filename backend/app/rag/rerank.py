"""可切换重排。none 保持融合顺序；llm 失败时退回融合顺序。"""
from __future__ import annotations

import logging
from dataclasses import replace

from app.rag.schemas import RetrievedChunk


logger = logging.getLogger("uvicorn.error")


def rerank_chunks(query: str, chunks: list[RetrievedChunk], *, strategy: str) -> list[RetrievedChunk]:
    mode = (strategy or "none").strip().lower()
    if mode in {"", "none"} or len(chunks) <= 1:
        return list(chunks)
    if mode != "llm":
        logger.warning("Unknown RAG reranker %s, keeping fused order", strategy)
        return list(chunks)
    try:
        from app.llm.factory import create_llm_client

        catalog = "\n".join(f"{index}. id={item.id} text={item.content[:240]}" for index, item in enumerate(chunks, start=1))
        payload = create_llm_client().generate_json(
            (
                "按与查询的相关性从高到低排列下列片段 id。"
                "只返回 JSON：{\"ids\": [\"...\"]}。不要新增 id。\n"
                f"查询：{query}\n{catalog}"
            ),
            system_prompt="你是检索重排器，只返回 JSON。",
            operation_name="rag_rerank",
        )
    except Exception:
        logger.exception("LLM rerank failed, keeping fused order")
        return list(chunks)
    raw_ids = payload.get("ids") if isinstance(payload, dict) else None
    if not isinstance(raw_ids, list):
        return list(chunks)
    by_id = {item.id: item for item in chunks}
    ordered: list[RetrievedChunk] = []
    seen: set[str] = set()
    for raw in raw_ids:
        doc_id = str(raw)
        if doc_id in by_id and doc_id not in seen:
            ordered.append(by_id[doc_id])
            seen.add(doc_id)
    for item in chunks:
        if item.id not in seen:
            ordered.append(item)
    return [replace(item, score=float(len(ordered) - index)) for index, item in enumerate(ordered)]

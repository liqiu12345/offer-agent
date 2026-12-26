"""离线检索回归：打印指标，并把未命中查询写入 failure_samples。不上传实验。"""
from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.rag.corpus import chunk_to_retrieved  # noqa: E402
from app.rag.embeddings import DeterministicEmbeddingService  # noqa: E402
from app.rag.eval import EvalCase  # noqa: E402
from app.rag.indexer import load_knowledge_chunks  # noqa: E402
from app.rag.schemas import RetrievedChunk  # noqa: E402
from app.v3.eval.retrieval_harness import run_retrieval_harness  # noqa: E402


def main() -> None:
    sample_path = ROOT / "knowledge" / "eval" / "samples.json"
    payload = json.loads(sample_path.read_text(encoding="utf-8"))
    chunks = [chunk_to_retrieved(item) for item in load_knowledge_chunks()]
    for item in payload.get("questions", []):
        chunks.append(
            RetrievedChunk(
                id=str(item["id"]),
                role_slug=str(item["role_slug"]),
                role_name=str(item.get("role_name") or item["role_slug"]),
                doc_type="question_bank",
                section_title=str(item["content"])[:40],
                content=str(item["content"]),
                source_path="eval/question_bank",
                corpus="question_bank",
            )
        )
    cases = [
        EvalCase(
            query=str(item["query"]),
            role_slug=str(item["role_slug"]),
            keywords=tuple(str(keyword) for keyword in item["keywords"]),
        )
        for item in payload["cases"]
    ]
    report = run_retrieval_harness(
        chunks,
        cases,
        DeterministicEmbeddingService(256),
        failure_path=ROOT / "data" / "failure_samples.json",
    )
    print(
        "queries={queries} hit_rate={hit_rate:.2%} question_bank_coverage={question_bank_coverage:.2%} failures={failure_count}".format(
            **report
        )
    )
    print(f"failure_samples={report['failure_path']}")


if __name__ == "__main__":
    main()

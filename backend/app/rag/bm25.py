"""关键词召回。分数只用于排序，融合时改用名次。"""
from __future__ import annotations

import math
from dataclasses import replace

from app.rag.embeddings import TOKEN_RE
from app.rag.schemas import RetrievedChunk


def tokenize(text: str) -> list[str]:
    return [token.lower() for token in TOKEN_RE.findall(text or "")]


class BM25Index:
    def __init__(self, chunks: list[RetrievedChunk], *, k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks = list(chunks)
        self.k1 = k1
        self.b = b
        self._docs = [tokenize(item.content) for item in self.chunks]
        self._tf: list[dict[str, int]] = []
        self._df: dict[str, int] = {}
        total_length = 0
        for tokens in self._docs:
            counts: dict[str, int] = {}
            for token in tokens:
                counts[token] = counts.get(token, 0) + 1
            self._tf.append(counts)
            total_length += len(tokens)
            for token in counts:
                self._df[token] = self._df.get(token, 0) + 1
        self._avgdl = (total_length / len(self._docs)) if self._docs else 0.0

    def search(self, query: str, limit: int) -> list[RetrievedChunk]:
        if limit <= 0 or not self.chunks:
            return []
        query_tokens = tokenize(query)
        if not query_tokens:
            return []
        scored: list[tuple[float, int]] = []
        total = len(self._docs)
        for index, counts in enumerate(self._tf):
            doc_len = len(self._docs[index])
            score = 0.0
            for token in query_tokens:
                freq = counts.get(token, 0)
                if freq <= 0:
                    continue
                df = self._df.get(token, 0)
                idf = math.log(1 + (total - df + 0.5) / (df + 0.5))
                denom = freq + self.k1 * (1 - self.b + self.b * doc_len / self._avgdl) if self._avgdl else freq + self.k1
                score += idf * (freq * (self.k1 + 1)) / denom
            if score > 0:
                scored.append((score, index))
        scored.sort(key=lambda item: item[0], reverse=True)
        results: list[RetrievedChunk] = []
        for score, index in scored[:limit]:
            results.append(replace(self.chunks[index], score=score))
        return results

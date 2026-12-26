"""计划阶段的可检索语料：岗位文档 + 当前用户题库。"""
from __future__ import annotations

from app.rag.indexer import load_knowledge_chunks
from app.rag.schemas import DOC_TYPE_LABELS, ROLE_PROFILES, KnowledgeChunk, RetrievedChunk


def question_to_chunk(item: dict) -> KnowledgeChunk:
    profile = ROLE_PROFILES.get(str(item.get("role_slug") or ""))
    role_name = profile.display_name if profile else str(item.get("role_slug") or "")
    question = str(item.get("question") or "").strip()
    answer = str(item.get("reference_answer") or "").strip()
    content = "\n".join(
        part
        for part in (
            f"岗位：{role_name}",
            f"文档类型：{DOC_TYPE_LABELS['question_bank']}",
            f"题目：{question}",
            f"参考答案：{answer}" if answer else "",
        )
        if part
    )
    return KnowledgeChunk(
        id=str(item["id"]),
        role_slug=str(item["role_slug"]),
        role_name=role_name,
        doc_type="question_bank",
        section_title=question[:40],
        content=content,
        source_path=str(item.get("source_filename") or "question_bank"),
        corpus="question_bank",
        user_id=str(item.get("user_id") or "0"),
    )


def chunk_to_retrieved(chunk: KnowledgeChunk) -> RetrievedChunk:
    return RetrievedChunk(
        id=chunk.id,
        role_slug=chunk.role_slug,
        role_name=chunk.role_name,
        doc_type=chunk.doc_type,
        section_title=chunk.section_title,
        content=chunk.content,
        source_path=chunk.source_path,
        corpus=chunk.corpus,
        user_id=chunk.user_id,
    )


def load_planning_corpus(role_slug: str, user_id: int | None) -> list[RetrievedChunk]:
    from app.db.store import Store

    chunks = [
        chunk_to_retrieved(item)
        for item in load_knowledge_chunks()
        if item.role_slug == role_slug
    ]
    if user_id is None:
        return chunks
    try:
        items = Store().list_question_bank_items(user_id, role_slug)
    except Exception:
        return chunks
    for item in items:
        chunks.append(chunk_to_retrieved(question_to_chunk(item)))
    return chunks

import logging

from app.core.config import settings
from app.core.logging_utils import log_payload
from app.rag.corpus import load_planning_corpus
from app.rag.embeddings import create_embedding_service
from app.rag.milvus_store import MilvusLiteStore
from app.rag.rerank import rerank_chunks
from app.rag.rrf import reciprocal_rank_fusion
from app.rag.schemas import DOC_TYPE_LABELS, PlanningRAGContext, RetrievedChunk, normalize_role


logger = logging.getLogger("uvicorn.error")


class PlanningRAGService:
    def retrieve_for_planning(
        self,
        *,
        target_role: str,
        job_title: str,
        language: str,
        difficulty_level: str,
        technical_skills: list[str],
        highlights: list[str],
        resume_text: str,
        trace_id: str = "",
        user_id: int | None = None,
    ) -> PlanningRAGContext:
        role_profile = normalize_role(target_role, job_title)
        if role_profile is None:
            logger.info(
                "[trace_id=%s] Planning RAG skipped because role normalization failed: target_role=%s job_title=%s",
                trace_id or "-",
                target_role or "-",
                job_title or "-",
            )
            return PlanningRAGContext()

        query = self._build_query(
            role_name=role_profile.display_name,
            language=language,
            difficulty_level=difficulty_level,
            technical_skills=technical_skills,
            highlights=highlights,
            resume_text=resume_text,
        )
        try:
            if settings.rag_enabled:
                sources = self._hybrid_search(
                    query=query,
                    role_slug=role_profile.slug,
                    user_id=user_id,
                )
            elif user_id is not None:
                # 向量 RAG 关闭时，仍可用 BM25 把用户题库注入计划。
                sources = self._question_bank_search(
                    query=query,
                    role_slug=role_profile.slug,
                    user_id=user_id,
                )
            else:
                return PlanningRAGContext()
        except Exception:
            logger.exception(
                "[trace_id=%s] Planning RAG failed unexpectedly: role=%s",
                trace_id or "-",
                role_profile.display_name,
            )
            return PlanningRAGContext(
                role_slug=role_profile.slug,
                role_name=role_profile.display_name,
                query=query,
                focus_points=list(role_profile.default_focus_points),
            )

        context = self._pack_context(role_name=role_profile.display_name, sources=sources)
        if not sources:
            logger.warning(
                "[trace_id=%s] Planning RAG returned no hits: role=%s query=%s",
                trace_id or "-",
                role_profile.display_name,
                query,
            )
        result = PlanningRAGContext(
            role_slug=role_profile.slug,
            role_name=role_profile.display_name,
            query=query,
            context=context,
            focus_points=list(role_profile.default_focus_points),
            sources=sources,
        )
        logger.info(
            "[trace_id=%s] Planning RAG hits: role=%s count=%s hits=%s",
            trace_id or "-",
            role_profile.display_name,
            len(sources),
            [
                {
                    "doc_type": item.doc_type,
                    "section_title": item.section_title,
                    "source_path": item.source_path,
                    "score": item.score,
                }
                for item in sources
            ],
        )
        log_payload(logger, logging.INFO, "Planning RAG retrieval result", result.to_log_dict(), trace_id=trace_id)
        return result

    def _hybrid_search(self, *, query: str, role_slug: str, user_id: int | None) -> list[RetrievedChunk]:
        if settings.V3_RETRIEVAL_GUARD_ENABLED:
            from app.v3.retrieval_guard import get_guard, guarded_search
            from app.v3.tools.registry import PLANNING, search_planning_chunks

            candidate_k = max(settings.rag_top_k, settings.rag_candidate_k)
            corpus = load_planning_corpus(role_slug, user_id)

            def vector_search() -> list[RetrievedChunk]:
                query_vector = create_embedding_service().embed_query(query)
                return MilvusLiteStore().search(
                    query_vector=query_vector,
                    role_slug=role_slug,
                    limit=candidate_k,
                    user_id=user_id,
                )

            def bm25_search() -> list[RetrievedChunk]:
                return search_planning_chunks(corpus, query, limit=candidate_k, worker=PLANNING)

            def fuse(vector_hits: list[RetrievedChunk], lexical_hits: list[RetrievedChunk]) -> list[RetrievedChunk]:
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
        candidate_k = max(settings.rag_top_k, settings.rag_candidate_k)
        lexical = load_planning_corpus(role_slug, user_id)
        vector_hits: list[RetrievedChunk] = []
        try:
            embedding_service = create_embedding_service()
            query_vector = embedding_service.embed_query(query)
            store = MilvusLiteStore()
            vector_hits = store.search(
                query_vector=query_vector,
                role_slug=role_slug,
                limit=candidate_k,
                user_id=user_id,
            )
        except Exception:
            logger.exception("Planning vector retrieval failed, continuing with BM25: role=%s", role_slug)
        from app.v3.tools.registry import PLANNING, search_planning_chunks

        lexical_hits = search_planning_chunks(lexical, query, limit=candidate_k, worker=PLANNING)
        fused = reciprocal_rank_fusion(
            [vector_hits, lexical_hits],
            top_k=candidate_k,
            k=max(1, settings.rag_rrf_k),
        )
        reranked = rerank_chunks(query, fused, strategy=settings.rag_reranker)
        return reranked[: settings.rag_top_k]

    def _question_bank_search(self, *, query: str, role_slug: str, user_id: int) -> list[RetrievedChunk]:
        from app.db.store import Store
        from app.rag.corpus import chunk_to_retrieved, question_to_chunk

        chunks = [chunk_to_retrieved(question_to_chunk(item)) for item in Store().list_question_bank_items(user_id, role_slug)]
        if not chunks:
            return []
        from app.v3.tools.registry import PLANNING, search_planning_chunks

        return search_planning_chunks(chunks, query, limit=settings.rag_top_k, worker=PLANNING)

    @staticmethod
    def _build_query(
        *,
        role_name: str,
        language: str,
        difficulty_level: str,
        technical_skills: list[str],
        highlights: list[str],
        resume_text: str,
    ) -> str:
        resume_excerpt = " ".join((resume_text or "").split())[:240]
        return "\n".join(
            [
                f"岗位: {role_name}",
                f"技术语言: {language or '不限'}",
                f"面试难度: {difficulty_level or '入门'}",
                f"简历亮点: {', '.join(highlights[:6]) or '暂无'}",
                f"技术技能: {', '.join(technical_skills[:8]) or '暂无'}",
                f"简历摘要: {resume_excerpt or '暂无'}",
                "检索目标: 岗位JD、必备技能、常见面试题、重点考察维度、参考题",
            ]
        )

    @staticmethod
    def _pack_context(*, role_name: str, sources: list[RetrievedChunk]) -> str:
        if not sources:
            return ""
        question_sources = [item for item in sources if item.corpus == "question_bank" or item.doc_type == "question_bank"]
        role_sources = [item for item in sources if item not in question_sources]
        grouped: dict[str, list[RetrievedChunk]] = {}
        for source in role_sources:
            grouped.setdefault(source.doc_type, []).append(source)
        sections: list[str] = [f"岗位知识库命中角色：{role_name}"]
        for doc_type in ("jd", "skills", "questions", "rubric"):
            items = grouped.get(doc_type, [])
            if not items:
                continue
            lines = [f"{DOC_TYPE_LABELS.get(doc_type, doc_type)}："]
            for item in items:
                lines.append(f"- {item.section_title}")
                lines.append(item.content)
            sections.append("\n".join(lines))
        role_text = "\n\n".join(section for section in sections if section.strip())[:2400]
        if not question_sources:
            return role_text
        lines = ["参考题（只吸收考察方向，生成计划时改写，不要照抄原文）："]
        for item in question_sources:
            lines.append(f"- {item.section_title}")
            lines.append(item.content)
        question_text = "\n".join(lines)[:1200]
        return "\n\n".join(part for part in (role_text, question_text) if part.strip())

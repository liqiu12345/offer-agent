"""用户题库：按文件和题目去重，版本只增不改，并尽量写入向量索引。"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from app.core.config import settings
from app.core.errors import ErrorCode, raise_app_error
from app.db.store import Store
from app.rag.corpus import question_to_chunk
from app.rag.question_parser import file_content_hash, parse_question_bank, question_content_hash
from app.rag.schemas import ROLE_PROFILES, V2_TARGET_ROLE_TO_SLUG


logger = logging.getLogger("uvicorn.error")

_ALLOWED_SUFFIXES = {".txt", ".md", ".docx"}


class QuestionBankService:
    def __init__(self, store: Store | None = None) -> None:
        self.store = store or Store()

    def list_items(self, user_id: int, role: str) -> dict[str, Any]:
        role_slug = self._role_slug(role)
        items = self.store.list_question_bank_items(user_id, role_slug)
        version = max((int(item["import_version"]) for item in items), default=0)
        return {
            "role_slug": role_slug,
            "version": version,
            "items": [_public_item(item) for item in items],
        }

    def delete_item(self, user_id: int, item_id: str) -> None:
        if not self.store.delete_question_bank_item(user_id, item_id):
            raise_app_error(404, ErrorCode.QUESTION_BANK_NOT_FOUND, "题目不存在")
        self._delete_vectors([item_id])
        _invalidate_retrieval_cache(user_id)

    def import_file(self, *, user_id: int, role: str, filename: str, content: bytes) -> dict[str, Any]:
        role_slug = self._role_slug(role)
        suffix = _suffix(filename)
        if suffix not in _ALLOWED_SUFFIXES:
            raise_app_error(400, ErrorCode.QUESTION_BANK_INVALID, "题库仅支持 txt、md、docx")
        text = _extract_text(filename, suffix, content)
        questions = parse_question_bank(text)
        if not questions:
            raise_app_error(400, ErrorCode.QUESTION_BANK_INVALID, "没有解析出题目。请使用“题目：”或编号列表。")

        digest = file_content_hash(content)
        existing_import = self.store.find_question_bank_import(user_id, role_slug, digest)
        if existing_import:
            return {
                "role_slug": role_slug,
                "version": int(existing_import["version"]),
                "added": 0,
                "skipped": int(existing_import["added_count"]) + int(existing_import["skipped_count"]),
                "duplicate_file": True,
                "indexed": False,
                "items": [],
            }

        version = self.store.next_question_bank_version(user_id, role_slug)
        added: list[dict[str, Any]] = []
        skipped = 0
        timestamp = datetime.now(timezone.utc).isoformat()
        for question in questions:
            content_hash = question_content_hash(question["question"])
            if self.store.find_question_bank_item_by_hash(user_id, role_slug, content_hash):
                skipped += 1
                continue
            record = {
                "id": uuid.uuid4().hex,
                "user_id": user_id,
                "role_slug": role_slug,
                "content_hash": content_hash,
                "question": question["question"],
                "reference_answer": question["reference_answer"],
                "source_filename": filename,
                "import_version": version,
                "created_at": timestamp,
            }
            self.store.insert_question_bank_item(record)
            added.append(record)

        self.store.insert_question_bank_import(
            {
                "id": uuid.uuid4().hex,
                "user_id": user_id,
                "role_slug": role_slug,
                "filename": filename,
                "content_hash": digest,
                "version": version,
                "added_count": len(added),
                "skipped_count": skipped,
                "created_at": timestamp,
            }
        )
        indexed = self._index_vectors(added) if added else False
        if added:
            _invalidate_retrieval_cache(user_id)
        return {
            "role_slug": role_slug,
            "version": version,
            "added": len(added),
            "skipped": skipped,
            "duplicate_file": False,
            "indexed": indexed,
            "items": [_public_item(item) for item in added],
        }

    def _role_slug(self, role: str) -> str:
        raw = (role or "").strip()
        slug = V2_TARGET_ROLE_TO_SLUG.get(raw, raw)
        if slug not in ROLE_PROFILES:
            raise_app_error(400, ErrorCode.QUESTION_BANK_INVALID, "当前岗位还没有题库，请选择后端或前端")
        return slug

    def _index_vectors(self, items: list[dict[str, Any]]) -> bool:
        if not settings.rag_enabled or not items:
            return False
        try:
            from app.rag.embeddings import create_embedding_service
            from app.rag.indexer import rebuild_role_knowledge_index
            from app.rag.milvus_store import MilvusLiteStore

            store = MilvusLiteStore()
            if not store.has_collection() or not store.has_hybrid_schema():
                rebuild_role_knowledge_index()
                return True

            chunks = [question_to_chunk(item) for item in items]
            embedder = create_embedding_service()
            vectors = embedder.embed_documents([chunk.content for chunk in chunks])
            for chunk, vector in zip(chunks, vectors, strict=False):
                chunk.embedding = vector
            store.insert_chunks(chunks)
            return True
        except Exception:
            logger.exception("Question bank vector index skipped")
            return False

    def _delete_vectors(self, ids: list[str]) -> None:
        if not settings.rag_enabled:
            return
        try:
            from app.rag.milvus_store import MilvusLiteStore

            MilvusLiteStore().delete_ids(ids)
        except Exception:
            logger.exception("Question bank vector delete skipped")


def _invalidate_retrieval_cache(user_id: int) -> None:
    from app.v3.retrieval_guard import invalidate_retrieval_cache

    invalidate_retrieval_cache(user_id=user_id)


def _public_item(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item["id"],
        "role_slug": item["role_slug"],
        "question": item["question"],
        "reference_answer": item.get("reference_answer") or "",
        "source_filename": item.get("source_filename") or "",
        "version": int(item.get("import_version") or 0),
        "created_at": item.get("created_at") or "",
    }


def _suffix(filename: str) -> str:
    lowered = (filename or "").lower()
    dot = lowered.rfind(".")
    return lowered[dot:] if dot >= 0 else ""


def _extract_text(filename: str, suffix: str, content: bytes) -> str:
    if suffix in {".txt", ".md"}:
        return content.decode("utf-8", errors="ignore")
    from io import BytesIO

    from docx import Document

    document = Document(BytesIO(content))
    return "\n".join(paragraph.text for paragraph in document.paragraphs)

"""分层健康检查。探测失败记为 degraded，不抛 500，也不发送补全请求。"""

from __future__ import annotations

from app.core.config import settings


def detailed_health() -> dict[str, str]:
    database = _probe_database()
    llm = "ok" if _has_llm_key() else "degraded"
    milvus = _probe_milvus()
    status = "ok" if database == "ok" and llm == "ok" else "degraded"
    return {"status": status, "database": database, "llm": llm, "milvus": milvus}


def _probe_database() -> str:
    try:
        from app.db.store import get_connection

        with get_connection() as connection:
            connection.execute("SELECT 1")
    except Exception:
        return "degraded"
    return "ok"


def _has_llm_key() -> bool:
    return any(
        value.strip()
        for value in (
            settings.openai_api_key,
            settings.anthropic_api_key,
            settings.volcengine_api_key,
            settings.deepseek_api_key,
        )
    )


def _probe_milvus() -> str:
    path = settings.milvus_lite_db_file
    try:
        if not path.is_file():
            return "degraded"
        with path.open("rb"):
            return "ok"
    except Exception:
        return "degraded"

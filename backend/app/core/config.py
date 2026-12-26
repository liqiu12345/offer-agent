from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
SHARED_SECRETS = Path.home() / ".codingflow" / "secrets.env"


def _env_files() -> tuple[Path, ...]:
    files: list[Path] = [BASE_DIR / ".env"]
    if SHARED_SECRETS.is_file():
        files.append(SHARED_SECRETS)
    return tuple(files)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=_env_files(), env_file_encoding="utf-8", extra="ignore")

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Priority (earlier wins): explicit init > OS env > project/.env + ~/.codingflow/secrets.env.
        # Keys live in system env / shared secrets; project .env keeps non-secret defaults only.
        return init_settings, env_settings, dotenv_settings, file_secret_settings

    app_name: str = "Offer Agent"
    app_env: str = "development"
    jwt_secret: str = "change-me-to-a-random-secret-at-least-32b"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 10080
    default_interview_quota: int = 50
    database_path: str = str(DATA_DIR / "offer_agent.db")
    log_file_path: str = str(BASE_DIR / "logs" / "offer_agent.log")
    log_level: str = "INFO"
    log_max_bytes: int = 10 * 1024 * 1024
    log_backup_count: int = 5
    log_payload_max_chars: int = 0
    cors_origins_raw: str = Field(default="http://localhost:5173", alias="CORS_ORIGINS")
    stream_chunk_size: int = 10
    stream_delay_ms: int = 25
    stream_interview_chunk_size: int = 2
    stream_interview_delay_ms: int = 36
    llm_timeout_seconds: int = 300
    llm_provider: str = ""
    llm_model: str = ""
    openai_api_key: str = ""
    openai_base_url: str = ""
    rag_enabled: bool = False
    rag_collection_name: str = "role_knowledge"
    rag_top_k: int = 4
    rag_candidate_k: int = 8
    rag_reranker: str = "none"
    rag_rrf_k: int = 60
    rag_embedding_provider: str = "local"
    rag_embedding_model: str = "hash-embedding-v1"
    rag_embedding_dimension: int = 256
    rag_knowledge_dir: str = str(BASE_DIR / "knowledge")
    milvus_lite_db_path: str = str(DATA_DIR / "milvus_lite.db")
    anthropic_api_key: str = ""
    anthropic_base_url: str = ""
    volcengine_api_key: str = ""
    volcengine_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    langsmith_tracing: bool = True
    langsmith_api_key: str = ""
    langsmith_project: str = "offer-agent"
    langsmith_endpoint: str = ""
    interview_context_max_messages: int = 12
    interview_context_max_chars: int = 4000
    interview_topic_summary_llm_min_chars: int = 200
    interview_stale_reply_lock_seconds: int = 300
    V3_SESSION_GRAPH_ENABLED: bool = True
    V3_COST_GUARD_ENABLED: bool = True
    V3_COST_GUARD_MAX_CALLS: int = 40
    V3_COST_GUARD_MAX_CHARS: int = 200000
    V3_LLM_CONCURRENCY: int = 8
    V3_INPUT_GUARD_ENABLED: bool = True
    V3_REALTIME_WS_ENABLED: bool = True
    V3_HEALTH_DETAIL_ENABLED: bool = True
    V3_RETRIEVAL_GUARD_ENABLED: bool = True
    V3_RETRIEVAL_CACHE_SIZE: int = 32
    V3_RETRIEVAL_BREAKER_THRESHOLD: int = 3
    V3_SUPERVISOR_ENABLED: bool = True
    V3_REPORT_HITL_ENABLED: bool = True
    V3_REDACTION_ENABLED: bool = True
    V3_DIFFICULTY_HINT_ENABLED: bool = True

    @property
    def database_file(self) -> Path:
        raw = Path(self.database_path)
        return raw if raw.is_absolute() else (BASE_DIR / raw).resolve()

    @property
    def log_file(self) -> Path:
        raw = Path(self.log_file_path)
        return raw if raw.is_absolute() else (BASE_DIR / raw).resolve()

    @property
    def rag_knowledge_path(self) -> Path:
        raw = Path(self.rag_knowledge_dir)
        return raw if raw.is_absolute() else (BASE_DIR / raw).resolve()

    @property
    def milvus_lite_db_file(self) -> Path:
        raw = Path(self.milvus_lite_db_path)
        return raw if raw.is_absolute() else (BASE_DIR / raw).resolve()

    @property
    def cors_origins(self) -> list[str]:
        value = self.cors_origins_raw.strip()
        if not value:
            return ["http://localhost:5173"]
        return [item.strip() for item in value.split(",") if item.strip()]


settings = Settings()
settings.database_file.parent.mkdir(parents=True, exist_ok=True)
settings.log_file.parent.mkdir(parents=True, exist_ok=True)
settings.rag_knowledge_path.mkdir(parents=True, exist_ok=True)
settings.milvus_lite_db_file.parent.mkdir(parents=True, exist_ok=True)

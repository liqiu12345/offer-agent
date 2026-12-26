import logging
import os
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.auth import router as auth_router
from app.api.routes.interview_options import router as interview_options_router
from app.api.routes.interviews import router as interviews_router
from app.api.routes.question_bank import router as question_bank_router
from app.api.routes.learning import router as learning_router
from app.api.routes.resumes import router as resumes_router
from app.core.config import settings
from app.core.errors import register_exception_handlers
from app.core.langsmith_tracing import LANGSMITH_ENABLED, apply_langsmith_env
from app.core.logging_utils import setup_logging
from app.db.store import init_db
from app.v3.report_routes import build_report_router


logger = logging.getLogger("uvicorn.error")


def _log_startup_diagnostics() -> None:
    tracing_on = apply_langsmith_env() or LANGSMITH_ENABLED
    logger.info(
        "LangSmith tracing: enabled=%s project=%s has_key=%s",
        tracing_on,
        settings.langsmith_project or "offer-agent",
        bool((settings.langsmith_api_key or os.environ.get("LANGSMITH_API_KEY") or "").strip()),
    )
    if settings.llm_provider in {"anthropic", "claude", "claude_code"}:
        base_url = settings.anthropic_base_url or "https://api.anthropic.com"
        has_key = bool(settings.anthropic_api_key)
    elif settings.llm_provider == "openai":
        base_url = settings.openai_base_url or "https://api.openai.com/v1"
        has_key = bool(settings.openai_api_key)
    elif settings.llm_provider in {"volcengine", "volc", "ark", "huoshan"}:
        base_url = settings.volcengine_base_url
        has_key = bool(settings.volcengine_api_key)
    elif settings.llm_provider in {"deepseek"}:
        base_url = settings.deepseek_base_url or "https://api.deepseek.com"
        has_key = bool(settings.deepseek_api_key or os.environ.get("DEEPSEEK_API_KEY", "").strip())
    else:
        base_url = "-"
        has_key = False
    logger.info(
        "LLM config loaded: env_file=%s provider=%s model=%s base_url=%s has_key=%s log_file=%s",
        settings.model_config.get("env_file"),
        settings.llm_provider,
        settings.llm_model or "-",
        base_url,
        has_key,
        settings.log_file,
    )
    logger.info("V3 session graph routes: enabled=%s", settings.V3_SESSION_GRAPH_ENABLED)
    logger.info("V3 realtime websocket: enabled=%s", settings.V3_REALTIME_WS_ENABLED)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    setup_logging()
    init_db()
    _log_startup_diagnostics()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
register_exception_handlers(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api_router = APIRouter(prefix="/api")
api_router.include_router(auth_router)
api_router.include_router(interview_options_router)
api_router.include_router(interviews_router)
api_router.include_router(learning_router)
api_router.include_router(resumes_router)
api_router.include_router(question_bank_router)
api_router.include_router(build_report_router())
if settings.V3_SESSION_GRAPH_ENABLED:
    from app.v3.routes import build_v3_router

    api_router.include_router(build_v3_router())
if settings.V3_REALTIME_WS_ENABLED:
    from app.v3.realtime.routes import build_realtime_router

    api_router.include_router(build_realtime_router())
if settings.V3_HEALTH_DETAIL_ENABLED:
    from app.v3.health import detailed_health

    @app.get("/healthz/detail")
    def health_detail() -> dict:
        return detailed_health()
app.include_router(api_router)


@app.get("/healthz")
def healthcheck() -> dict:
    return {"status": "ok", "app": settings.app_name}

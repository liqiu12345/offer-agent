"""Optional LangSmith tracing helpers (env apply + runnable config)."""
from __future__ import annotations

import os
from typing import Any

from app.core.config import settings


def apply_langsmith_env() -> bool:
    """Export LangSmith settings into process env for LangChain auto-tracing.

    Returns True when tracing is enabled and a Key is available.
    """
    enabled = bool(settings.langsmith_tracing)
    api_key = (settings.langsmith_api_key or os.environ.get("LANGSMITH_API_KEY") or "").strip()
    if not enabled or not api_key:
        os.environ["LANGCHAIN_TRACING_V2"] = "false"
        return False

    project = (settings.langsmith_project or "offer-agent").strip()
    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = api_key
    os.environ["LANGCHAIN_API_KEY"] = api_key
    os.environ["LANGSMITH_PROJECT"] = project
    os.environ["LANGCHAIN_PROJECT"] = project
    endpoint = (settings.langsmith_endpoint or "").strip()
    if endpoint:
        os.environ["LANGSMITH_ENDPOINT"] = endpoint
        os.environ["LANGCHAIN_ENDPOINT"] = endpoint
    return True


def _agent_tag(operation_name: str) -> str:
    name = (operation_name or "").strip().lower()
    if name.startswith("planning_"):
        return "agent:planning"
    if name.startswith("interview_evaluation") or name.startswith("evaluation_"):
        return "agent:evaluation"
    if name.startswith("interview_"):
        return "agent:interview"
    if name.startswith("resume_"):
        return "agent:resume"
    return "agent:other"


def build_runnable_config(
    *,
    operation_name: str,
    provider: str = "",
    model: str = "",
    trace_id: str = "",
) -> dict[str, Any]:
    """Build LangChain/LangGraph runnable config with run_name / tags / metadata."""
    op = (operation_name or "generic").strip() or "generic"
    provider_name = (provider or settings.llm_provider or "unknown").strip() or "unknown"
    model_name = (model or settings.llm_model or "").strip()
    tags = [
        f"provider:{provider_name}",
        f"operation:{op}",
        _agent_tag(op),
    ]
    return {
        "run_name": op,
        "tags": tags,
        "metadata": {
            "operation": op,
            "provider": provider_name,
            "model": model_name,
            "trace_id": trace_id or "",
            "app": settings.app_name,
        },
    }


# Apply once at import so scripts / workers also pick up tracing before first LLM call.
LANGSMITH_ENABLED = apply_langsmith_env()

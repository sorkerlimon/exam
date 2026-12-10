"""LangSmith tracing setup.

Reads keys from Settings and exports the env vars LangSmith expects
*before* any traced code runs.
"""

from __future__ import annotations

import os

from langsmith import traceable  # noqa: F401  (re-exported for convenience)

from app.core.config import get_settings


def setup_tracing() -> None:
    """Configure LangSmith env vars + export provider API keys to os.environ.

    NeMo Guardrails and other integrations read keys from the process
    environment, so we export them here once at startup.
    """
    settings = get_settings()

    # export LLM provider keys for integrations that read os.environ
    env_keys = {
        "GROQ_API_KEY": settings.groq_api_key,
        "NVIDIA_NIM_API_KEY": settings.nvidia_nim_api_key,
        "NVIDIA_API_KEY": settings.nvidia_nim_api_key,
        "MISTRAL_API_KEY": settings.mistral_api_key,
    }
    for env_name, value in env_keys.items():
        if value:
            os.environ.setdefault(env_name, value)

    if settings.langsmith_api_key:
        os.environ.setdefault("LANGSMITH_API_KEY", settings.langsmith_api_key)
        os.environ.setdefault("LANGCHAIN_API_KEY", settings.langsmith_api_key)

    if settings.langchain_tracing_v2:
        os.environ.setdefault("LANGCHAIN_TRACING_V2", "true")

    os.environ.setdefault("LANGCHAIN_PROJECT", settings.langchain_project)

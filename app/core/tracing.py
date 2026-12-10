"""LangSmith tracing setup.

Reads keys from Settings and exports the env vars LangSmith expects
*before* any traced code runs.
"""

from __future__ import annotations

import os

from langsmith import traceable  # noqa: F401  (re-exported for convenience)

from app.core.config import get_settings


def setup_tracing() -> None:
    """Configure LangSmith env vars from application settings."""
    settings = get_settings()

    if settings.langsmith_api_key:
        os.environ.setdefault("LANGSMITH_API_KEY", settings.langsmith_api_key)
        os.environ.setdefault("LANGCHAIN_API_KEY", settings.langsmith_api_key)

    if settings.langchain_tracing_v2:
        os.environ.setdefault("LANGCHAIN_TRACING_V2", "true")

    os.environ.setdefault("LANGCHAIN_PROJECT", settings.langchain_project)

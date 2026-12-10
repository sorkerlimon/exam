"""Application settings loaded from environment / .env file."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # LLM provider keys
    groq_api_key: str | None = None
    nvidia_nim_api_key: str | None = None
    mistral_api_key: str | None = None

    # Vision LLM selection
    vision_provider: str = "groq"  # groq | nvidia | mistral
    vision_model: str | None = None  # override default model per provider
    vision_fallback_provider: str | None = "nvidia"
    vision_temperature: float = 0.0

    # Indra OCR
    indra_threads: int = 4

    # Escalation threshold
    ocr_min_confidence: float = 0.60

    # LangSmith
    langsmith_api_key: str | None = None
    langchain_tracing_v2: bool = True
    langchain_project: str = "exam-ocr"

    # RAG
    qdrant_path: str = "data/qdrant"
    qdrant_collection: str = "exam_pages"
    embedding_model: str = "intfloat/multilingual-e5-large"
    chunk_target_chars: int = 1500
    chunk_overlap_chars: int = 200
    rag_top_k: int = 5

    # LLM pricing for cost tracking ($ per 1M tokens). 0 = free tier.
    llm_input_price_per_mtok: float = 0.0
    llm_output_price_per_mtok: float = 0.0


@lru_cache
def get_settings() -> Settings:
    return Settings()

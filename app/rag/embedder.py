"""Embedding wrapper around fastembed (local ONNX, multilingual).

multilingual-e5 models require "query: "/"passage: " prefixes —
handled automatically based on the model name.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Iterator

import numpy as np
from fastembed import TextEmbedding as FastEmbedModel

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _get_model() -> FastEmbedModel:
    settings = get_settings()
    logger.info("Loading embedding model %s (first run downloads weights)...", settings.embedding_model)
    return FastEmbedModel(model_name=settings.embedding_model)


def _needs_e5_prefix(model_name: str) -> bool:
    return "e5" in model_name.lower()


def _embed(texts: list[str], prefix: str) -> list[list[float]]:
    model_name = get_settings().embedding_model
    prepared = [f"{prefix}{t}" for t in texts] if _needs_e5_prefix(model_name) else texts
    return [v.tolist() for v in _get_model().embed(prepared)]


def embed_passages(texts: list[str]) -> list[list[float]]:
    """Embed document chunks for ingestion."""
    return _embed(texts, "passage: ")


def embed_query(text: str) -> list[float]:
    """Embed a search query."""
    return _embed([text], "query: ")[0]


def embedding_dim() -> int:
    """Probe the model's vector dimension (cached)."""
    vec = embed_query("dimension probe")
    return len(vec)

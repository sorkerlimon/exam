"""Retrieval: question -> embed -> Qdrant search -> ranked chunks."""

from __future__ import annotations

import logging

from langsmith import traceable

from app.core.config import get_settings
from app.rag import embedder, vectorstore
from app.rag.schemas import RetrievedChunk
from app.rag.scope import Scope

logger = logging.getLogger(__name__)


@traceable(name="retrieve", run_type="retriever")
def retrieve(
    question: str,
    top_k: int | None = None,
    scope: Scope | None = None,
) -> list[RetrievedChunk]:
    """Embed the question and return the top-k most similar chunks."""
    settings = get_settings()
    vector = embedder.embed_query(question)
    limit = top_k or settings.rag_top_k
    results = vectorstore.search(vector, top_k=limit, scope=scope)
    logger.info(
        "retrieve: question=%r top_k=%d scope=%s scores=%s",
        question[:60],
        limit,
        (scope.cache_key_parts() if scope else {}),
        [round(r.score, 3) for r in results],
    )
    return results


def format_context(chunks: list[RetrievedChunk]) -> str:
    """Render retrieved chunks as a numbered context block for the LLM."""
    parts = []
    for i, r in enumerate(chunks, 1):
        c = r.chunk
        scope_bits = "/".join(
            x for x in (c.board, c.subject, c.chapter) if x
        )
        scope_tag = f" | {scope_bits}" if scope_bits else ""
        header = (
            f"[Source {i}: {c.page_id}.png{scope_tag} | similarity={r.score:.2f}]"
        )
        parts.append(f"{header}\n{c.text}")
    return "\n\n".join(parts)

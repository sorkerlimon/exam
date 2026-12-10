"""Retrieval: question -> embed -> Qdrant search -> ranked chunks."""

from __future__ import annotations

import logging

from langsmith import traceable

from app.core.config import get_settings
from app.rag import embedder, vectorstore
from app.rag.schemas import RetrievedChunk

logger = logging.getLogger(__name__)


@traceable(name="retrieve", run_type="retriever")
def retrieve(question: str, top_k: int | None = None) -> list[RetrievedChunk]:
    """Embed the question and return the top-k most similar chunks."""
    settings = get_settings()
    vector = embedder.embed_query(question)
    results = vectorstore.search(vector, top_k=top_k or settings.rag_top_k)
    logger.info(
        "retrieve: question=%r top_k=%d scores=%s",
        question[:60],
        top_k or settings.rag_top_k,
        [round(r.score, 3) for r in results],
    )
    return results


def format_context(chunks: list[RetrievedChunk]) -> str:
    """Render retrieved chunks as a numbered context block for the LLM."""
    parts = []
    for i, r in enumerate(chunks, 1):
        c = r.chunk
        header = f"[Source {i}: {c.page_id}.png | similarity={r.score:.2f}]"
        parts.append(f"{header}\n{c.text}")
    return "\n\n".join(parts)

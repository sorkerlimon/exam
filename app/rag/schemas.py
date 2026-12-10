"""Data models for the RAG pipeline."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Chunk(BaseModel):
    """A retrievable text chunk with provenance metadata."""

    chunk_id: str
    page_id: str
    text: str
    chunk_index: int
    block_label: str | None = None
    bbox: list[float] | None = None
    image_path: str | None = None


class RetrievedChunk(BaseModel):
    """A chunk returned by vector search, with similarity score."""

    chunk: Chunk
    score: float


class QAResult(BaseModel):
    """Answer to a user question with citations."""

    question: str
    answer: str
    citations: list[str] = Field(default_factory=list)
    retrieved_chunks: list[RetrievedChunk] = Field(default_factory=list)
    model: str | None = None
    intent: str | None = None
    intent_confidence: float | None = None
    cache_hit: bool = False

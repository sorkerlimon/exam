"""Data models for the RAG pipeline."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.rag.scope import Scope


class Chunk(BaseModel):
    """A retrievable text chunk with provenance metadata."""

    chunk_id: str
    page_id: str
    text: str
    chunk_index: int
    block_label: str | None = None
    bbox: list[float] | None = None
    image_path: str | None = None
    board: str | None = None
    subject: str | None = None
    chapter: str | None = None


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
    scope: Scope | None = None
    skill_id: str | None = None


class CacheEntry(BaseModel):
    """One semantic-cache hit payload."""

    question: str
    answer: str
    intent: str
    scope: Scope = Field(default_factory=Scope)
    citations: list[str] = Field(default_factory=list)
    model: str | None = None
    score: float = 0.0

"""Qdrant embedded-mode vector store (file-backed, no server)."""

from __future__ import annotations

import atexit
import logging
import uuid
from functools import lru_cache
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from app.core.config import get_settings
from app.rag.schemas import Chunk, RetrievedChunk
from app.rag.scope import Scope

logger = logging.getLogger(__name__)

QDRANT_NS = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")  # URL namespace

_KEYWORD_FIELDS = ("board", "subject", "chapter", "page_id", "intent", "skill_id")


@lru_cache(maxsize=1)
def _get_client() -> QdrantClient:
    settings = get_settings()
    path = Path(settings.qdrant_path)
    path.mkdir(parents=True, exist_ok=True)
    client = QdrantClient(path=str(path))
    # close explicitly at exit — avoids __del__ firing during interpreter
    # teardown (ImportError: sys.meta_path is None)
    atexit.register(client.close)
    return client


def get_client() -> QdrantClient:
    """Public accessor for shared embedded Qdrant client."""
    return _get_client()


def _point_id(chunk: Chunk) -> str:
    return str(uuid.uuid5(QDRANT_NS, f"{chunk.page_id}:{chunk.chunk_index}"))


def _ensure_payload_indexes(collection_name: str) -> None:
    client = _get_client()
    for field in _KEYWORD_FIELDS:
        try:
            client.create_payload_index(
                collection_name=collection_name,
                field_name=field,
                field_schema=qm.PayloadSchemaType.KEYWORD,
            )
        except Exception:  # noqa: BLE001 — already indexed / unsupported
            pass


def ensure_collection(vector_size: int) -> None:
    """Create the pages collection if missing; recreate if dimension changed."""
    settings = get_settings()
    client = _get_client()
    name = settings.qdrant_collection
    existing = {c.name: c for c in client.get_collections().collections}

    if name not in existing:
        client.create_collection(
            collection_name=name,
            vectors_config=qm.VectorParams(size=vector_size, distance=qm.Distance.COSINE),
        )
        logger.info("Created Qdrant collection '%s' (dim=%d)", name, vector_size)
    else:
        info = client.get_collection(name)
        current = info.config.params.vectors.size
        if current != vector_size:
            logger.warning(
                "Recreating collection '%s': dim %d -> %d", name, current, vector_size
            )
            client.delete_collection(name)
            client.create_collection(
                collection_name=name,
                vectors_config=qm.VectorParams(
                    size=vector_size, distance=qm.Distance.COSINE
                ),
            )

    _ensure_payload_indexes(name)


def ensure_cache_collection(vector_size: int) -> None:
    """Create the semantic query-cache collection if missing."""
    settings = get_settings()
    client = _get_client()
    name = settings.cache_collection
    existing = {c.name: c for c in client.get_collections().collections}

    if name not in existing:
        client.create_collection(
            collection_name=name,
            vectors_config=qm.VectorParams(size=vector_size, distance=qm.Distance.COSINE),
        )
        logger.info("Created cache collection '%s' (dim=%d)", name, vector_size)

    _ensure_payload_indexes(name)


def _scope_to_filter(scope: Scope | None) -> qm.Filter | None:
    if scope is None or scope.is_empty():
        return None
    must = [
        qm.FieldCondition(key=key, match=qm.MatchValue(value=value))
        for key, value in scope.cache_key_parts().items()
    ]
    return qm.Filter(must=must) if must else None


def upsert_chunks(chunks: list[Chunk], vectors: list[list[float]]) -> int:
    """Insert/update chunks. Idempotent — same page+index overwrites."""
    settings = get_settings()
    client = _get_client()
    points = [
        qm.PointStruct(
            id=_point_id(chunk),
            vector=vector,
            payload={
                "chunk_id": chunk.chunk_id,
                "page_id": chunk.page_id,
                "text": chunk.text,
                "chunk_index": chunk.chunk_index,
                "block_label": chunk.block_label,
                "bbox": chunk.bbox,
                "image_path": chunk.image_path,
                "board": chunk.board,
                "subject": chunk.subject,
                "chapter": chunk.chapter,
            },
        )
        for chunk, vector in zip(chunks, vectors)
    ]
    client.upsert(collection_name=settings.qdrant_collection, points=points)
    return len(points)


def search(
    query_vector: list[float],
    top_k: int | None = None,
    scope: Scope | None = None,
) -> list[RetrievedChunk]:
    """Similarity search, optionally filtered by curriculum scope."""
    settings = get_settings()
    client = _get_client()
    response = client.query_points(
        collection_name=settings.qdrant_collection,
        query=query_vector,
        query_filter=_scope_to_filter(scope),
        limit=top_k or settings.rag_top_k,
        with_payload=True,
    )
    results = []
    for point in response.points:
        p = point.payload or {}
        results.append(
            RetrievedChunk(
                score=float(point.score or 0.0),
                chunk=Chunk(
                    chunk_id=p.get("chunk_id", ""),
                    page_id=p.get("page_id", ""),
                    text=p.get("text", ""),
                    chunk_index=p.get("chunk_index", 0),
                    block_label=p.get("block_label"),
                    bbox=p.get("bbox"),
                    image_path=p.get("image_path"),
                    board=p.get("board"),
                    subject=p.get("subject"),
                    chapter=p.get("chapter"),
                ),
            )
        )
    return results


def delete_by_page_id(page_id: str) -> int:
    """Delete every chunk belonging to ``page_id``. Returns deleted count estimate."""
    settings = get_settings()
    client = _get_client()
    # Count first for summary (scroll is fine for embedded/local sizes)
    prior = client.count(
        collection_name=settings.qdrant_collection,
        count_filter=qm.Filter(
            must=[qm.FieldCondition(key="page_id", match=qm.MatchValue(value=page_id))]
        ),
        exact=True,
    )
    client.delete(
        collection_name=settings.qdrant_collection,
        points_selector=qm.FilterSelector(
            filter=qm.Filter(
                must=[
                    qm.FieldCondition(
                        key="page_id", match=qm.MatchValue(value=page_id)
                    )
                ]
            )
        ),
    )
    deleted = int(getattr(prior, "count", 0) or 0)
    logger.info("Deleted %d points for page_id=%s", deleted, page_id)
    return deleted


def collection_stats() -> dict:
    """Return point count etc. for CLI feedback."""
    settings = get_settings()
    client = _get_client()
    info = client.get_collection(settings.qdrant_collection)
    return {
        "points": getattr(info, "points_count", None),
        "vectors_count": getattr(info, "vectors_count", None),
    }

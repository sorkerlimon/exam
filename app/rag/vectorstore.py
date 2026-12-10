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

logger = logging.getLogger(__name__)

QDRANT_NS = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")  # URL namespace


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


def _point_id(chunk: Chunk) -> str:
    return str(uuid.uuid5(QDRANT_NS, f"{chunk.page_id}:{chunk.chunk_index}"))


def ensure_collection(vector_size: int) -> None:
    """Create the collection if missing; recreate if dimension changed."""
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
        return

    info = client.get_collection(name)
    current = info.config.params.vectors.size
    if current != vector_size:
        logger.warning(
            "Recreating collection '%s': dim %d -> %d", name, current, vector_size
        )
        client.delete_collection(name)
        client.create_collection(
            collection_name=name,
            vectors_config=qm.VectorParams(size=vector_size, distance=qm.Distance.COSINE),
        )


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
            },
        )
        for chunk, vector in zip(chunks, vectors)
    ]
    client.upsert(collection_name=settings.qdrant_collection, points=points)
    return len(points)


def search(query_vector: list[float], top_k: int | None = None) -> list[RetrievedChunk]:
    """Similarity search, returns chunks scored by cosine similarity."""
    settings = get_settings()
    client = _get_client()
    response = client.query_points(
        collection_name=settings.qdrant_collection,
        query=query_vector,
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
                ),
            )
        )
    return results


def collection_stats() -> dict:
    """Return point count etc. for CLI feedback."""
    settings = get_settings()
    client = _get_client()
    info = client.get_collection(settings.qdrant_collection)
    return {
        "points": getattr(info, "points_count", None),
        "vectors_count": getattr(info, "vectors_count", None),
    }

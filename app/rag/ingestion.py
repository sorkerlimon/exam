"""Ingestion: images -> Indra OCR -> chunks -> embeddings -> Qdrant."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

from langsmith import traceable

from app.core.config import get_settings
from app.core.tracing import setup_tracing
from app.extraction import ocr_engine
from app.extraction.preprocess import (
    SUPPORTED_SUFFIXES,
    load_image_gray,
    normalize_for_ocr,
)
from app.rag import chunker, embedder, vectorstore

logger = logging.getLogger(__name__)
setup_tracing()


def collect_images(folder: str | Path) -> list[Path]:
    """Return sorted image files in a folder."""
    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"Not a directory: {folder}")
    return sorted(
        p for p in folder.iterdir() if p.suffix.lower() in SUPPORTED_SUFFIXES
    )


@traceable(name="ingest_image", run_type="chain")
def ingest_image(image_path: Path) -> dict:
    """OCR one image and upsert its chunks into the vector store."""
    page_id = image_path.stem  # e.g. page_0085
    gray = normalize_for_ocr(load_image_gray(image_path))
    ocr = ocr_engine.ocr_image_array(gray.astype(np.uint8))

    chunks = chunker.chunk_ocr_result(ocr, page_id=page_id, image_path=str(image_path))
    if not chunks:
        return {"page_id": page_id, "chunks": 0, "warning": "no_chunks"}

    vectors = embedder.embed_passages([c.text for c in chunks])
    vectorstore.upsert_chunks(chunks, vectors)
    return {"page_id": page_id, "chunks": len(chunks), "chars": sum(len(c.text) for c in chunks)}


@traceable(name="ingest_folder", run_type="chain")
def ingest_folder(folder: str | Path) -> dict:
    """Ingest every image in a folder. Returns per-file summary."""
    settings = get_settings()
    vectorstore.ensure_collection(embedder.embedding_dim())

    images = collect_images(folder)
    results = []
    for i, img in enumerate(images, 1):
        print(f"[{i}/{len(images)}] ingesting {img.name} ...")
        try:
            stats = ingest_image(img)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Failed to ingest %s", img)
            stats = {"page_id": img.stem, "chunks": 0, "error": str(exc)}
        results.append(stats)
        print(f"      -> {stats}")

    total_chunks = sum(r.get("chunks", 0) for r in results)
    store_stats = vectorstore.collection_stats()
    return {
        "files": len(images),
        "chunks_written": total_chunks,
        "collection": settings.qdrant_collection,
        "store": store_stats,
        "results": results,
    }

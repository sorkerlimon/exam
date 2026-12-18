"""Ingestion: images -> Indra OCR -> chunks -> embeddings -> Qdrant.

Supports CDC-style incremental ingest via a sha256 manifest: unchanged
pages are skipped; changed pages replace their vectors; deleted pages
are removed from Qdrant.
"""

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
from app.rag import cache as query_cache
from app.rag import cdc, chunker, embedder, vectorstore
from app.rag.scope import Scope, scope_from_path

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
def ingest_image(image_path: Path, *, replace: bool = True) -> dict:
    """OCR one image and upsert its chunks into the vector store.

    When ``replace`` is True, existing points for this page_id are deleted
    first so fewer chunks cannot leave orphans.
    """
    page_id = image_path.stem  # e.g. page_0085
    scope = scope_from_path(image_path)
    if replace:
        vectorstore.delete_by_page_id(page_id)

    gray = normalize_for_ocr(load_image_gray(image_path))
    ocr = ocr_engine.ocr_image_array(gray.astype(np.uint8))

    chunks = chunker.chunk_ocr_result(
        ocr,
        page_id=page_id,
        image_path=str(image_path),
        board=scope.board,
        subject=scope.subject,
        chapter=scope.chapter,
    )
    if not chunks:
        return {
            "page_id": page_id,
            "chunks": 0,
            "warning": "no_chunks",
            "scope": scope.model_dump(),
            "action": "ingested",
        }

    vectors = embedder.embed_passages([c.text for c in chunks])
    vectorstore.upsert_chunks(chunks, vectors)
    return {
        "page_id": page_id,
        "chunks": len(chunks),
        "chars": sum(len(c.text) for c in chunks),
        "scope": scope.model_dump(),
        "action": "ingested",
    }


def _delete_page_record(rec: dict) -> dict:
    page_id = str(rec.get("page_id") or Path(str(rec.get("path_key", ""))).stem)
    deleted = vectorstore.delete_by_page_id(page_id)
    return {
        "page_id": page_id,
        "path_key": rec.get("path_key"),
        "chunks_deleted": deleted,
        "action": "deleted",
    }


@traceable(name="ingest_folder", run_type="chain")
def ingest_folder(folder: str | Path, *, full: bool = False) -> dict:
    """Ingest a folder with CDC: only new/changed/deleted pages are applied."""
    settings = get_settings()
    vectorstore.ensure_collection(embedder.embedding_dim())
    vectorstore.ensure_cache_collection(embedder.embedding_dim())

    folder_path = Path(folder)
    folder_scope = scope_from_path(folder_path)
    images = collect_images(folder_path)
    changes = cdc.detect_changes(folder_path, images, full=full)

    to_ingest = list(changes.added) + list(changes.changed)
    print(
        f"CDC: {len(changes.added)} added, {len(changes.changed)} changed, "
        f"{len(changes.unchanged)} unchanged, {len(changes.deleted)} deleted"
        + (" (full rebuild)" if full else "")
    )

    manifest = cdc.load_manifest()
    results: list[dict] = []
    content_mutated = False

    # Deletes first
    for i, rec in enumerate(changes.deleted, 1):
        print(f"[delete {i}/{len(changes.deleted)}] {rec.get('path_key')} ...")
        try:
            stats = _delete_page_record(rec)
            cdc.remove_manifest_record(manifest, str(rec["path_key"]))
            content_mutated = True
        except Exception as exc:  # noqa: BLE001
            logger.exception("Failed to delete %s", rec.get("path_key"))
            stats = {
                "page_id": rec.get("page_id"),
                "path_key": rec.get("path_key"),
                "error": str(exc),
                "action": "delete_failed",
            }
        results.append(stats)
        print(f"      -> {stats}")

    # Ingest added/changed
    for i, img in enumerate(to_ingest, 1):
        kind = "added" if img in changes.added else "changed"
        print(f"[{i}/{len(to_ingest)}] {kind} {img.name} ...")
        try:
            fp = cdc.fingerprint(img)
            stats = ingest_image(img, replace=True)
            stats["change"] = kind
            cdc.upsert_manifest_record(
                manifest,
                image=img,
                fp=fp,
                chunks=int(stats.get("chunks") or 0),
                scope=stats.get("scope") or folder_scope.model_dump(),
            )
            content_mutated = True
        except Exception as exc:  # noqa: BLE001
            logger.exception("Failed to ingest %s", img)
            stats = {
                "page_id": img.stem,
                "chunks": 0,
                "error": str(exc),
                "action": "ingest_failed",
                "change": kind,
            }
        results.append(stats)
        print(f"      -> {stats}")

    for img in changes.unchanged:
        results.append(
            {
                "page_id": img.stem,
                "path_key": cdc.path_key(img),
                "action": "skipped",
                "change": "unchanged",
            }
        )

    cdc.save_manifest(manifest)

    # Stale semantic answers after chapter content changes
    cache_invalidated = 0
    if content_mutated:
        cache_invalidated = query_cache.invalidate_scope(
            Scope(
                board=folder_scope.board,
                subject=folder_scope.subject,
                chapter=folder_scope.chapter,
            )
            if not folder_scope.is_empty()
            else Scope()
        )

    total_chunks = sum(
        r.get("chunks", 0) for r in results if r.get("action") == "ingested"
    )
    store_stats = vectorstore.collection_stats()
    return {
        "files": len(images),
        "mode": "full" if full else "cdc",
        "cdc": {
            "added": len(changes.added),
            "changed": len(changes.changed),
            "unchanged": len(changes.unchanged),
            "deleted": len(changes.deleted),
        },
        "chunks_written": total_chunks,
        "cache_invalidated": cache_invalidated,
        "collection": settings.qdrant_collection,
        "manifest": str(cdc.manifest_path()),
        "scope": folder_scope.model_dump(),
        "store": store_stats,
        "results": results,
    }

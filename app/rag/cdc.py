"""Change-data capture for image ingest.

Tracks per-file sha256 in a JSON manifest so folder ingest only
OCR/embeds new or changed pages, and removes deleted pages from Qdrant.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path

from app.core.config import get_settings

logger = logging.getLogger(__name__)

MANIFEST_VERSION = 1


@dataclass(frozen=True)
class FileFingerprint:
    path_key: str
    page_id: str
    sha256: str
    size: int
    mtime: float


@dataclass(frozen=True)
class ChangeSet:
    added: list[Path]
    changed: list[Path]
    unchanged: list[Path]
    deleted: list[dict]  # manifest records for missing files


def _project_root() -> Path:
    # app/rag/cdc.py -> repo root
    return Path(__file__).resolve().parents[2]


def path_key(path: Path) -> str:
    """Stable relative key for manifest entries."""
    path = path.resolve()
    root = _project_root()
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def file_sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            block = fh.read(chunk_size)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def fingerprint(path: Path) -> FileFingerprint:
    stat = path.stat()
    return FileFingerprint(
        path_key=path_key(path),
        page_id=path.stem,
        sha256=file_sha256(path),
        size=stat.st_size,
        mtime=stat.st_mtime,
    )


def manifest_path() -> Path:
    settings = get_settings()
    path = Path(settings.ingest_manifest_path)
    if not path.is_absolute():
        path = _project_root() / path
    return path


def load_manifest() -> dict:
    path = manifest_path()
    if not path.exists():
        return {"version": MANIFEST_VERSION, "files": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Corrupt ingest manifest %s: %s — starting fresh", path, exc)
        return {"version": MANIFEST_VERSION, "files": {}}
    if not isinstance(data, dict) or "files" not in data:
        return {"version": MANIFEST_VERSION, "files": {}}
    data.setdefault("version", MANIFEST_VERSION)
    data.setdefault("files", {})
    return data


def save_manifest(manifest: dict) -> None:
    path = manifest_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    tmp.replace(path)


def _folder_prefix(folder: Path) -> str:
    key = path_key(folder)
    return key if key.endswith("/") else f"{key}/"


def records_for_folder(manifest: dict, folder: Path) -> dict[str, dict]:
    """Manifest rows whose path sits under ``folder``."""
    prefix = _folder_prefix(folder)
    folder_key = path_key(folder)
    out: dict[str, dict] = {}
    for key, rec in (manifest.get("files") or {}).items():
        if key == folder_key or key.startswith(prefix):
            out[key] = rec
    return out


def detect_changes(folder: Path, images: list[Path], *, full: bool = False) -> ChangeSet:
    """Compare folder images to the ingest manifest."""
    manifest = load_manifest()
    known = records_for_folder(manifest, folder)

    added: list[Path] = []
    changed: list[Path] = []
    unchanged: list[Path] = []
    seen_keys: set[str] = set()

    for image in images:
        fp = fingerprint(image)
        seen_keys.add(fp.path_key)
        prev = known.get(fp.path_key)
        if full or prev is None:
            (added if prev is None else changed).append(image)
            if full and prev is not None:
                if prev.get("sha256") == fp.sha256:
                    # still force re-ingest on --full
                    pass
            continue
        if prev.get("sha256") != fp.sha256:
            changed.append(image)
        else:
            unchanged.append(image)

    deleted = [
        {"path_key": key, **rec}
        for key, rec in known.items()
        if key not in seen_keys
    ]
    return ChangeSet(
        added=added,
        changed=changed,
        unchanged=unchanged,
        deleted=deleted,
    )


def upsert_manifest_record(
    manifest: dict,
    *,
    image: Path,
    fp: FileFingerprint,
    chunks: int,
    scope: dict,
) -> None:
    manifest.setdefault("files", {})[fp.path_key] = {
        "page_id": fp.page_id,
        "sha256": fp.sha256,
        "size": fp.size,
        "mtime": fp.mtime,
        "chunks": chunks,
        "board": scope.get("board"),
        "subject": scope.get("subject"),
        "chapter": scope.get("chapter"),
        "image_path": str(image),
        "ingested_at": time.time(),
    }


def remove_manifest_record(manifest: dict, path_key_value: str) -> None:
    files = manifest.setdefault("files", {})
    files.pop(path_key_value, None)

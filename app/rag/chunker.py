"""Chunking: OCR layout blocks/lines -> overlapping text chunks.

Uses Indra's block structure when available (headings, paragraphs,
tables) so chunks respect document layout; falls back to line grouping.
"""

from __future__ import annotations

import re

from app.core.config import get_settings
from app.extraction.schemas import OcrResult
from app.rag.schemas import Chunk

_WORD_RE = re.compile(r"\S+")


def _word_count(text: str) -> int:
    return len(_WORD_RE.findall(text))


def _split_long_text(text: str, max_chars: int, overlap: int) -> list[str]:
    """Split oversized text on paragraph/sentence boundaries with overlap."""
    if len(text) <= max_chars:
        return [text]

    pieces: list[str] = []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    current = ""

    def flush() -> None:
        nonlocal current
        if current.strip():
            pieces.append(current.strip())
        current = ""

    for para in paragraphs:
        candidate = f"{current}\n{para}".strip() if current else para
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                flush()
            # paragraph itself too big -> hard-split on sentences then chars
            if len(para) > max_chars:
                for i in range(0, len(para), max_chars - overlap):
                    pieces.append(para[i : i + max_chars].strip())
            else:
                current = para
    flush()
    return [p for p in pieces if p]


def chunk_ocr_result(
    ocr: OcrResult,
    page_id: str,
    image_path: str | None = None,
    *,
    board: str | None = None,
    subject: str | None = None,
    chapter: str | None = None,
) -> list[Chunk]:
    """Convert one page's OCR output into retrievable chunks."""
    settings = get_settings()
    max_chars = settings.chunk_target_chars
    overlap = settings.chunk_overlap_chars

    # Prefer layout blocks (better boundaries); fall back to raw lines
    units: list[tuple[str, str | None, list[float] | None]] = []
    if ocr.blocks:
        for b in ocr.blocks:
            text = str(b.get("text", "")).strip()
            if text:
                units.append(
                    (
                        text,
                        str(b.get("label", "")) or None,
                        list(b.get("bbox", [])) or None,
                    )
                )
    else:
        # group lines into ~max_chars pseudo-blocks
        buf, buf_label = "", None
        for line in ocr.lines:
            candidate = f"{buf}\n{line.text}".strip() if buf else line.text
            if len(candidate) <= max_chars:
                buf = candidate
            else:
                if buf:
                    units.append((buf, buf_label, None))
                buf = line.text
        if buf:
            units.append((buf, buf_label, None))

    chunks: list[Chunk] = []
    idx = 0
    for text, label, bbox in units:
        for piece in _split_long_text(text, max_chars, overlap):
            if _word_count(piece) < 5:  # skip tiny fragments
                continue
            chunks.append(
                Chunk(
                    chunk_id=f"{page_id}#{idx}",
                    page_id=page_id,
                    text=piece,
                    chunk_index=idx,
                    block_label=label,
                    bbox=bbox,
                    image_path=image_path,
                    board=board,
                    subject=subject,
                    chapter=chapter,
                )
            )
            idx += 1
    return chunks

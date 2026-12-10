"""Indra OCR wrapper.

Lazy-loads the ONNX converter once per process and exposes a small
function-based API returning normalized `OcrResult`s.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

import indra_ocr
import numpy as np

from app.core.config import get_settings
from app.core.exceptions import OCRError
from app.extraction.preprocess import (
    encode_image_base64,
    load_image_bgr,
    load_image_gray,
    normalize_for_ocr,
)
from app.extraction.schemas import OcrLine, OcrResult

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _get_converter() -> Any:
    """Load the Indra OCR converter once (models download on first run)."""
    settings = get_settings()
    logger.info("Loading Indra OCR models (first run downloads ~114MB)...")
    return indra_ocr.load(threads=settings.indra_threads)


def _to_ocr_result(page: Any) -> OcrResult:
    lines = [
        OcrLine(
            text=str(getattr(line, "text", "") or ""),
            confidence=float(getattr(line, "conf", 0.0) or 0.0),
            box=tuple(getattr(line, "box", ()) or ()) or None,
        )
        for line in getattr(page, "lines", []) or []
    ]
    return OcrResult(
        text="\n".join(line.text for line in lines if line.text),
        markdown=str(getattr(page, "markdown", "") or ""),
        lines=lines,
        blocks=list(getattr(page, "blocks", []) or []),
        page_source=str(getattr(page, "source", "unknown")),
        timings_ms=dict(getattr(page, "timings", {}) or {}),
    )


def ocr_image_array(gray: np.ndarray) -> OcrResult:
    """Run Indra OCR on an in-memory grayscale image."""
    try:
        converter = _get_converter()
        page = converter.ocr(gray)
        return _to_ocr_result(page)
    except Exception as exc:  # noqa: BLE001 - normalize engine errors
        raise OCRError(f"Indra OCR failed: {exc}") from exc


def ocr_file(image_path: str | Path) -> tuple[OcrResult, str]:
    """Run Indra OCR on an image file.

    Returns (OcrResult, base64_data_url) — the data URL is reused by the
    vision LLM stage so the image is only read/encoded once.
    """
    gray = normalize_for_ocr(load_image_gray(image_path))
    result = ocr_image_array(gray)
    # Sanity signal: BGR load also validates decodability for the vision path
    _ = load_image_bgr(image_path)
    return result, encode_image_base64(image_path)

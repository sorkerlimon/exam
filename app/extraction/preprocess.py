"""Image loading and normalization before OCR / vision calls."""

from __future__ import annotations

import base64
import io
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.core.exceptions import ImageLoadError

SUPPORTED_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


def load_image_gray(image_path: str | Path) -> np.ndarray:
    """Load an image file as a grayscale uint8 numpy array for Indra OCR."""
    path = Path(image_path)
    if path.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ImageLoadError(f"Unsupported image format: {path.suffix}")
    if not path.exists():
        raise ImageLoadError(f"Image not found: {path}")

    pil = Image.open(path)
    pil = ImageOps.exif_transpose(pil)  # honor EXIF rotation
    gray = ImageOps.grayscale(pil)
    return np.array(gray, dtype=np.uint8)


def load_image_bgr(image_path: str | Path) -> np.ndarray:
    """Load an image file as BGR numpy array (for OpenCV preprocessing)."""
    path = Path(image_path)
    img = cv2.imread(str(path))
    if img is None:
        raise ImageLoadError(f"Could not decode image: {path}")
    return img


def normalize_for_ocr(gray: np.ndarray) -> np.ndarray:
    """Light cleanup: upscale tiny images and autocontrast. Keeps it cheap."""
    h, w = gray.shape[:2]
    if max(h, w) < 1500:  # OCR accuracy drops sharply on small scans
        scale = 1500 / max(h, w)
        gray = cv2.resize(
            gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC
        )
    return cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX)


def encode_image_base64(image_path: str | Path, max_side: int = 2048) -> str:
    """Encode image as JPEG base64 data URL for vision LLM payloads."""
    pil = Image.open(image_path)
    pil = ImageOps.exif_transpose(pil).convert("RGB")
    pil.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    pil.save(buf, format="JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()

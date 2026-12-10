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


def encode_image_base64(image_path: str | Path, max_side: int = 3072) -> str:
    """Encode an image for vision while preserving PNG text detail."""
    path = Path(image_path)
    pil = Image.open(path)
    pil = ImageOps.exif_transpose(pil).convert("RGB")
    if max(pil.size) > max_side:
        pil.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)

    # PNG avoids JPEG ringing around small Bengali glyphs and dotted lines.
    output_format = "PNG" if path.suffix.lower() == ".png" else "JPEG"
    mime_type = "image/png" if output_format == "PNG" else "image/jpeg"
    buf = io.BytesIO()
    if output_format == "PNG":
        pil.save(buf, format=output_format, optimize=True)
    else:
        pil.save(buf, format=output_format, quality=95)
    return f"data:{mime_type};base64," + base64.b64encode(buf.getvalue()).decode()

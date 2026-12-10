"""CLI entry point: `uv run extract <image> [--pretty]`."""

from __future__ import annotations

import argparse
import json
import os
import sys

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.extraction.pipeline import extract_from_image


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        prog="extract",
        description="Extract structured fields from an exam answer-sheet image.",
    )
    parser.add_argument("image", help="Path to image file (png/jpg/tiff/bmp/webp)")
    parser.add_argument(
        "--pretty", action="store_true", help="Pretty-print JSON output"
    )
    parser.add_argument(
        "--no-trace", action="store_true", help="Disable LangSmith tracing"
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    setup_logging()
    settings = get_settings()
    if args.no_trace:
        os.environ["LANGSMITH_TRACING"] = "false"

    try:
        result = extract_from_image(args.image, settings=settings)
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1

    indent = 2 if args.pretty else None
    print(result.model_dump_json(indent=indent))
    return 0 if result.source != "failed" else 2


if __name__ == "__main__":
    sys.exit(main())

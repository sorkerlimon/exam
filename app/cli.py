"""CLI entry point.

Subcommands:
  extract <image>   - OCR + regex + vision fallback extraction
  ingest <folder>   - OCR all images -> chunk -> embed -> Qdrant
  query "<question>"- RAG question answering with citations
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import setup_logging


def _print_json(data, pretty: bool = False) -> None:
    indent = 2 if pretty else None
    print(json.dumps(data, ensure_ascii=False, indent=indent, default=str))


def cmd_extract(args) -> int:
    from app.extraction.pipeline import extract_from_image

    settings = get_settings()
    input_path = Path(args.image)

    if input_path.is_dir():
        image_paths = sorted(
            path
            for path in input_path.iterdir()
            if path.is_file() and path.suffix.lower() in {
                ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"
            }
        )
        if not image_paths:
            raise ValueError(f"No supported image files found in folder: {input_path}")

        results = []
        for index, image_path in enumerate(image_paths, start=1):
            print(f"\n=== Image {index}/{len(image_paths)}: {image_path.name} ===")
            result = extract_from_image(image_path, settings=settings)
            results.append(
                {
                    "image": str(image_path),
                    "result": result.model_dump(mode="json"),
                }
            )

        _print_json(results, pretty=args.pretty)
        return 0 if all(item["result"]["source"] != "failed" for item in results) else 2

    result = extract_from_image(input_path, settings=settings)
    _print_json(result.model_dump(mode="json"), pretty=args.pretty)
    return 0 if result.source != "failed" else 2


def cmd_ingest(args) -> int:
    from app.rag.ingestion import ingest_folder

    summary = ingest_folder(args.folder, full=args.full)
    _print_json(summary, pretty=True)
    return 0


def cmd_chat(args) -> int:
    from app.guardrails.chat import chat

    result = chat(args.message)
    # NeMo returns {"content": ..., ...} or event list depending on version
    content = result.get("content") if isinstance(result, dict) else str(result)
    print(content)
    return 0


def cmd_query(args) -> int:
    from app.rag.qa import answer_question

    result = answer_question(
        args.question,
        top_k=args.top_k,
        board=args.board,
        subject=args.subject,
        chapter=args.chapter,
        bypass_cache=args.no_cache,
    )
    _print_json(result.model_dump(mode="json"), pretty=True)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="exam",
        description="Exam extraction + RAG toolkit.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_extract = sub.add_parser("extract", help="Extract fields from one image")
    p_extract.add_argument("image", help="Path to image file")
    p_extract.add_argument("--pretty", action="store_true")
    p_extract.add_argument("--no-trace", action="store_true")
    p_extract.add_argument("-v", "--verbose", action="store_true")
    p_extract.set_defaults(func=cmd_extract)

    p_ingest = sub.add_parser(
        "ingest",
        help="Ingest a folder of images into RAG (CDC: only new/changed/deleted)",
    )
    p_ingest.add_argument("folder", help="Folder containing images")
    p_ingest.add_argument(
        "--full",
        action="store_true",
        help="Re-ingest every image (ignore CDC unchanged skips)",
    )
    p_ingest.add_argument("--no-trace", action="store_true")
    p_ingest.set_defaults(func=cmd_ingest)

    p_query = sub.add_parser("query", help="Ask a question over ingested pages")
    p_query.add_argument("question", help="Question in Bengali or English")
    p_query.add_argument("--top-k", type=int, default=None)
    p_query.add_argument("--board", default=None, help="Scope filter, e.g. ssc")
    p_query.add_argument(
        "--subject", default=None, help="Scope filter, e.g. bangla1st"
    )
    p_query.add_argument(
        "--chapter", default=None, help="Scope filter, e.g. ch1 or 1"
    )
    p_query.add_argument(
        "--no-cache",
        action="store_true",
        help="Skip semantic cache lookup (still stores a new entry)",
    )
    p_query.add_argument("--no-trace", action="store_true")
    p_query.set_defaults(func=cmd_query)

    p_chat = sub.add_parser("chat", help="Ask the guarded chatbot (NeMo rails)")
    p_chat.add_argument("message", help="User message")
    p_chat.add_argument("--no-trace", action="store_true")
    p_chat.set_defaults(func=cmd_chat)

    return parser


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    # backward compat: `extract <image>` with no subcommand
    argv = sys.argv[1:]
    known = {"extract", "ingest", "query", "chat", "-h", "--help"}
    if argv and argv[0] not in known and not argv[0].startswith("-"):
        argv = ["extract", *argv]

    parser = build_parser()
    args = parser.parse_args(argv)

    if getattr(args, "no_trace", False):
        os.environ["LANGSMITH_TRACING"] = "false"

    from app.core.tracing import setup_tracing

    setup_tracing()
    setup_logging()
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


def main_extract() -> int:
    """Legacy entry: `extract <image>` directly (kept for the old script name)."""
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    from app.core.tracing import setup_tracing

    setup_tracing()
    setup_logging()
    if len(sys.argv) < 2:
        print("usage: extract <image> [--pretty]", file=sys.stderr)
        return 2
    from app.core.config import get_settings
    from app.extraction.pipeline import extract_from_image

    pretty = "--pretty" in sys.argv
    image = next(a for a in sys.argv[1:] if not a.startswith("-"))
    try:
        if Path(image).is_dir():
            return cmd_extract(
                argparse.Namespace(image=image, pretty=pretty)
            )
        result = extract_from_image(image, settings=get_settings())
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    _print_json(result.model_dump(mode="json"), pretty=pretty)
    return 0 if result.source != "failed" else 2


if __name__ == "__main__":
    sys.exit(main())

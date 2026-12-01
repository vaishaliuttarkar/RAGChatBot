"""Phase 1 CLI: load and inspect approved Groww sources.

Examples:
    .\.venv\Scripts\python.exe -m backend.scripts.inspect_sources
    .\.venv\Scripts\python.exe -m backend.scripts.inspect_sources --sample-chars 800
"""

from __future__ import annotations

import argparse
import logging

from backend.config import configure_logging, settings
from backend.ingestion.loader import (
    DocumentLoadError,
    UnapprovedSourceError,
    load_documents,
    validate_approved_urls,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Load and inspect approved corpus documents.")
    parser.add_argument(
        "--url",
        action="append",
        dest="urls",
        help="Approved URL to load. Repeat to load a subset; default is all approved URLs.",
    )
    parser.add_argument("--sample-chars", type=int, default=500, help="Content sample length.")
    parser.add_argument("--timeout", type=float, default=30.0, help="Request timeout in seconds.")
    parser.add_argument("--retries", type=int, default=2, help="Attempts per source.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail immediately if any source fails instead of skipping it.",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    configure_logging(settings.log_level)
    logger = logging.getLogger(__name__)

    try:
        urls = validate_approved_urls(args.urls) if args.urls else None
        documents = load_documents(
            urls,
            timeout=args.timeout,
            retries=args.retries,
            continue_on_error=not args.strict,
        )
    except (UnapprovedSourceError, DocumentLoadError) as exc:
        logger.error("Loading failed: %s", exc)
        return 2

    print(f"Loaded {len(documents)} approved document(s):\n")
    for document in documents:
        print(f"Title: {document.page_title}")
        print(f"URL: {document.url}")
        print(f"Retrieved at: {document.retrieved_at}")
        print(f"Content chars: {len(document.content)}")
        sample = document.content[: max(0, args.sample_chars)]
        print("Sample:")
        print(sample)
        print("-" * 80)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

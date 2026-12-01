"""Phase 2 CLI: load approved sources, chunk them, and inspect the output.

Examples:
    .\.venv\Scripts\python.exe -m backend.scripts.inspect_chunks
    .\.venv\Scripts\python.exe -m backend.scripts.inspect_chunks --sample-chars 500
"""

from __future__ import annotations

import argparse
import logging
from collections import Counter

from backend.config import configure_logging, settings
from backend.ingestion.chunker import chunk_documents, summarize_chunks
from backend.ingestion.loader import (
    DocumentLoadError,
    UnapprovedSourceError,
    load_documents,
    validate_approved_urls,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Load and inspect chunked corpus documents.")
    parser.add_argument("--url", action="append", dest="urls", help="Approved URL subset.")
    parser.add_argument("--sample-chars", type=int, default=350, help="Sample text length per chunk.")
    parser.add_argument("--max-chunks", type=int, default=5, help="Max chunks printed per source.")
    parser.add_argument("--timeout", type=float, default=30.0, help="Request timeout in seconds.")
    parser.add_argument("--retries", type=int, default=2, help="Attempts per source.")
    parser.add_argument("--chunk-size", type=int, default=settings.chunk_size)
    parser.add_argument("--chunk-overlap", type=int, default=settings.chunk_overlap)
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail immediately if a source fails instead of skipping it.",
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
        chunks = chunk_documents(
            documents,
            chunk_size=args.chunk_size,
            chunk_overlap=args.chunk_overlap,
        )
    except (UnapprovedSourceError, DocumentLoadError, ValueError) as exc:
        logger.error("Chunking inspection failed: %s", exc)
        return 2

    summary = summarize_chunks(chunks)
    print(f"Strategy: {summary['strategy']}")
    print(f"Chunk size: {args.chunk_size} | overlap: {args.chunk_overlap}")
    print(f"Total chunks: {summary['total_chunks']}")
    print(f"Chunk lengths: {summary['min_chars']}-{summary['max_chars']} chars\n")

    printed_by_url: Counter[str] = Counter()
    for chunk in chunks:
        if printed_by_url[chunk.url] >= args.max_chunks:
            continue
        printed_by_url[chunk.url] += 1
        print(f"Chunk ID: {chunk.chunk_id}")
        print(f"Source: {chunk.page_title}")
        print(f"URL: {chunk.url}")
        print(f"Retrieved at: {chunk.retrieved_at}")
        print(f"Index: {chunk.chunk_index} | Chars: {len(chunk.text)}")
        print("Sample:")
        print(chunk.text[: max(0, args.sample_chars)])
        print("-" * 80)

    print("Chunks per source:")
    for url, count in summary["chunks_by_url"].items():  # type: ignore[union-attr]
        print(f"  {count:>3}  {url}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Phase 4 CLI: verify retrieval for sample factual queries.

Examples:
    .\.venv\Scripts\python.exe -m backend.scripts.inspect_retrieval
    .\.venv\Scripts\python.exe -m backend.scripts.inspect_retrieval --query "ELSS lock-in period" --top-k 5
"""

from __future__ import annotations

import argparse
import logging

from backend.config import configure_logging, settings
from backend.rag.retriever import Retriever

DEFAULT_QUERIES = (
    "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
    "What is the minimum SIP for HDFC Flexi Cap Direct Plan Growth?",
    "What is the lock-in period for HDFC ELSS Tax Saver Fund Direct Plan Growth?",
    "What is the exit load for HDFC Mid Cap Fund Direct Growth?",
    "What is the AUM of HDFC Mutual Fund?",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Inspect ChromaDB retrieval results.")
    parser.add_argument("--query", action="append", dest="queries", help="Query to test; repeatable.")
    parser.add_argument("--top-k", type=int, default=settings.top_k)
    parser.add_argument("--max-distance", type=float, default=0.75)
    parser.add_argument("--no-scheme-filter", action="store_true")
    parser.add_argument("--sample-chars", type=int, default=220)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    configure_logging(settings.log_level)

    retriever = Retriever(
        top_k=args.top_k,
        max_distance=args.max_distance,
        scheme_filtering=not args.no_scheme_filter,
    )

    queries = tuple(args.queries) if args.queries else DEFAULT_QUERIES
    for query in queries:
        result = retriever.retrieve(query)
        print(f"\nQuery: {query}")
        print(f"Found: {result.found} | filter: {result.filter_url or 'none'} | reason: {result.reason or '-'}")

        for index, chunk in enumerate(result.chunks, 1):
            print(f"  {index}. {chunk.chunk_id}")
            print(f"     title: {chunk.page_title}")
            print(f"     url: {chunk.url}")
            print(f"     distance: {chunk.distance} | similarity: {chunk.similarity}")
            print(f"     sample: {chunk.text[: max(0, args.sample_chars)].replace(chr(10), ' ')}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

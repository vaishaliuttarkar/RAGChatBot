"""Phase 5 CLI: verify grounded generation through Groq.

Examples:
    .\.venv\Scripts\python.exe -m backend.scripts.inspect_generation --query "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
"""

from __future__ import annotations

import argparse
import logging

from backend.config import configure_logging, settings
from backend.rag.generator import Generator
from backend.rag.retriever import Retriever

DEFAULT_QUERY = "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Inspect Groq-generated answers.")
    parser.add_argument("--query", default=DEFAULT_QUERY, help="Question to ask.")
    parser.add_argument("--top-k", type=int, default=settings.top_k)
    parser.add_argument("--max-distance", type=float, default=0.75)
    parser.add_argument("--no-scheme-filter", action="store_true")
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
    generator = Generator(retriever=retriever)
    result = generator.generate(args.query)

    print(f"Type: {result.type}")
    print(f"Answer: {result.answer}")
    print(f"Source: {result.citation['title']}")
    print(f"URL: {result.citation['url']}")
    print(f"{settings.freshness_prefix}{result.last_updated_from_sources}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

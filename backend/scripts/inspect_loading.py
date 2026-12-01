"""CLI helper to run and inspect Phase 1 Loading.

Usage:
    python -m backend.scripts.inspect_loading
"""

from __future__ import annotations

from backend.config import configure_logging, settings
from backend.ingestion.loader import inspect_documents, load_all_approved_documents


def main() -> None:
    configure_logging(settings.log_level)
    documents = load_all_approved_documents()
    print(inspect_documents(documents))


if __name__ == "__main__":
    main()

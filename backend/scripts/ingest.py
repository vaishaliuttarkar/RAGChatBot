"""Phase 3 CLI: run Loading -> Chunking -> Embedding -> ChromaDB ingestion.

Examples:
    .\.venv\Scripts\python.exe -m backend.scripts.ingest
    .\.venv\Scripts\python.exe -m backend.scripts.ingest --verify-query "expense ratio"
"""

from __future__ import annotations

import argparse
import logging

from backend.config import configure_logging, settings
from backend.ingestion.chunker import Chunk, chunk_documents, summarize_chunks
from backend.ingestion.embedder import Embedder
from backend.ingestion.loader import (
    DocumentLoadError,
    UnapprovedSourceError,
    load_documents,
    validate_approved_urls,
)
from backend.vectorstore.chroma import VectorStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build the ChromaDB vector index from approved corpus.")
    parser.add_argument("--url", action="append", dest="urls", help="Approved URL subset.")
    parser.add_argument("--timeout", type=float, default=30.0, help="Request timeout in seconds.")
    parser.add_argument("--retries", type=int, default=2, help="Attempts per source.")
    parser.add_argument("--batch-size", type=int, default=32, help="Embedding batch size.")
    parser.add_argument("--chunk-size", type=int, default=settings.chunk_size)
    parser.add_argument("--chunk-overlap", type=int, default=settings.chunk_overlap)
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail if any approved source cannot be loaded.",
    )
    parser.add_argument(
        "--skip-reload",
        action="store_true",
        help="Use existing Chroma collection instead of rebuilding it.",
    )
    parser.add_argument("--verify-query", help="Optional query to verify the vector store after ingestion.")
    return parser


def build_index(
    *,
    urls: tuple[str, ...] | None = None,
    timeout: float = 30.0,
    retries: int = 2,
    batch_size: int = 32,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
    strict: bool = False,
    rebuild: bool = True,
) -> dict[str, object]:
    """Execute the full ingestion pipeline and return a summary."""
    documents = load_documents(
        urls,
        timeout=timeout,
        retries=retries,
        continue_on_error=not strict,
    )
    chunks: list[Chunk] = chunk_documents(
        documents,
        chunk_size=chunk_size or settings.chunk_size,
        chunk_overlap=chunk_overlap if chunk_overlap is not None else settings.chunk_overlap,
    )

    embedder = Embedder()
    embeddings = embedder.embed([chunk.text for chunk in chunks], batch_size=batch_size)

    store = VectorStore()
    if rebuild:
        store.rebuild(chunks, embeddings)
    else:
        store.upsert_chunks(chunks, embeddings)

    return {
        "documents": len(documents),
        "chunks": len(chunks),
        "embedding_model": embedder.model_name,
        "embedding_dimension": embedder.dimension,
        "collection": store.collection_name,
        "vector_count": store.count(),
        "chunk_summary": summarize_chunks(chunks),
    }


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    configure_logging(settings.log_level)
    logger = logging.getLogger(__name__)

    try:
        urls = validate_approved_urls(args.urls) if args.urls else None
        summary = build_index(
            urls=urls,
            timeout=args.timeout,
            retries=args.retries,
            batch_size=args.batch_size,
            chunk_size=args.chunk_size,
            chunk_overlap=args.chunk_overlap,
            strict=args.strict,
            rebuild=not args.skip_reload,
        )
    except (UnapprovedSourceError, DocumentLoadError, ValueError) as exc:
        logger.error("Ingestion failed: %s", exc)
        return 2

    print("Ingestion complete:")
    print(f"  Documents loaded: {summary['documents']}")
    print(f"  Chunks created: {summary['chunks']}")
    print(f"  Embedding model: {summary['embedding_model']}")
    print(f"  Embedding dimension: {summary['embedding_dimension']}")
    print(f"  Chroma collection: {summary['collection']}")
    print(f"  Stored vectors: {summary['vector_count']}")

    if args.verify_query:
        embedder = Embedder()
        store = VectorStore()
        query_vector = embedder.embed_one(args.verify_query)
        result = store.query(query_vector, top_k=settings.top_k)
        ids = result.get("ids", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]
        print(f"\nVerification query: {args.verify_query}")
        for i, (chunk_id, metadata, distance) in enumerate(zip(ids, metadatas, distances), 1):
            print(f"  {i}. {chunk_id} | distance={distance:.4f}")
            print(f"     {metadata.get('page_title')}")
            print(f"     {metadata.get('url')}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

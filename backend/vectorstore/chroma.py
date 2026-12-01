"""Phase 3: ChromaDB persistent vector store.

Stores chunk text, embeddings, and citation metadata for approved sources.
"""

from __future__ import annotations

import atexit
import logging
import weakref
from pathlib import Path
from typing import Any, Iterable, Sequence

import chromadb

from backend.config import settings
from backend.ingestion.chunker import Chunk

logger = logging.getLogger(__name__)

REQUIRED_METADATA = ("url", "page_title", "chunk_index", "retrieved_at", "doc_id")

# Chroma 1.x keeps native SQLite/vector files open until the client is
# garbage-collected. Track clients so temporary stores can be closed in tests.
_open_clients: weakref.WeakSet[Any] = weakref.WeakSet()


@atexit.register
def _close_open_clients() -> None:
    for client in list(_open_clients):
        try:
            client.clear_system_cache()
        except Exception:  # pragma: no cover - best effort cleanup
            pass


class VectorStore:
    """Wrapper around a persistent ChromaDB collection."""

    def __init__(
        self,
        persist_dir: str | Path | None = None,
        collection_name: str | None = None,
        *,
        allow_reset: bool = False,
    ) -> None:
        self.persist_dir = Path(persist_dir or settings.chroma_path())
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name or settings.chroma_collection_name

        self._client = chromadb.PersistentClient(
            path=str(self.persist_dir),
            settings=chromadb.Settings(allow_reset=allow_reset),
        )
        _open_clients.add(self._client)
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(
            "Chroma collection ready: name=%s path=%s count=%s",
            self.collection_name,
            self.persist_dir,
            self.count(),
        )

    @property
    def collection(self) -> Any:
        """Expose the underlying Chroma collection for advanced queries."""
        return self._collection

    def count(self) -> int:
        """Return the number of stored vectors."""
        return int(self._collection.count())

    def close(self) -> None:
        """Release native Chroma caches so files can be removed on Windows."""
        try:
            self._client.clear_system_cache()
        except Exception:  # pragma: no cover - best effort cleanup
            pass
        _open_clients.discard(self._client)

    def reset(self) -> None:
        """Delete and recreate the collection for idempotent demo re-ingestion."""
        if self._collection.count() > 0:
            self._collection.delete(where={"url": {"$ne": "__never_match__"}})
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info("Chroma collection reset: %s", self.collection_name)

    @staticmethod
    def _chunk_metadata(chunk: Chunk) -> dict[str, Any]:
        metadata = {
            "url": chunk.url,
            "page_title": chunk.page_title,
            "chunk_index": int(chunk.chunk_index),
            "retrieved_at": chunk.retrieved_at,
            "doc_id": chunk.doc_id,
        }
        missing = [key for key in REQUIRED_METADATA if key not in metadata]
        if missing:
            raise ValueError(f"Chunk metadata is missing required fields: {missing}")
        return metadata

    def upsert_chunks(self, chunks: Sequence[Chunk], embeddings: Sequence[Sequence[float]]) -> None:
        """Upsert chunks and embeddings with citation metadata."""
        if len(chunks) != len(embeddings):
            raise ValueError("chunks and embeddings must have the same length")
        if not chunks:
            return

        ids: list[str] = []
        documents: list[str] = []
        metadatas: list[dict[str, Any]] = []
        vectors: list[list[float]] = []

        for chunk, embedding in zip(chunks, embeddings):
            ids.append(chunk.chunk_id)
            documents.append(chunk.text)
            metadatas.append(self._chunk_metadata(chunk))
            vectors.append([float(value) for value in embedding])

        self._collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=vectors,
            metadatas=metadatas,
        )
        logger.info("Upserted %s chunks into %s", len(chunks), self.collection_name)

    def rebuild(self, chunks: Sequence[Chunk], embeddings: Sequence[Sequence[float]]) -> None:
        """Replace the whole corpus with the provided chunks (idempotent)."""
        self.reset()
        self.upsert_chunks(chunks, embeddings)

    def query(
        self,
        query_embedding: Sequence[float],
        *,
        top_k: int | None = None,
        where: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Query the collection with an embedding vector."""
        k = top_k or settings.top_k
        if k <= 0:
            raise ValueError("top_k must be greater than 0")

        kwargs: dict[str, Any] = {
            "query_embeddings": [[float(value) for value in query_embedding]],
            "n_results": k,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        return self._collection.query(**kwargs)

    def get_by_ids(self, ids: Iterable[str]) -> dict[str, Any]:
        """Fetch stored records by chunk IDs."""
        return self._collection.get(ids=list(ids), include=["documents", "metadatas"])


_default_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    """Return a process-wide cached vector store."""
    global _default_store
    if _default_store is None:
        _default_store = VectorStore()
    return _default_store


__all__ = ["VectorStore", "get_vector_store", "REQUIRED_METADATA"]

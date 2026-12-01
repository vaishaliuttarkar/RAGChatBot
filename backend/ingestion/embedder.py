"""RAG Stage 3: Embedding.

Generate dense vector embeddings with the configured sentence-transformers
model (``all-MiniLM-L6-v2`` by default).
"""

from __future__ import annotations

import logging
from typing import Sequence

from sentence_transformers import SentenceTransformer

from backend.config import settings

logger = logging.getLogger(__name__)


class Embedder:
    """Thin wrapper around SentenceTransformer for corpus and query embeddings."""

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or settings.embedding_model
        logger.info("Loading embedding model: %s", self.model_name)
        self._model = SentenceTransformer(self.model_name)

    @property
    def dimension(self) -> int:
        """Return the embedding vector dimension."""
        return int(self._model.get_sentence_embedding_dimension())

    def embed(self, texts: Sequence[str], *, batch_size: int = 32) -> list[list[float]]:
        """Embed a batch of documents/chunks."""
        if not texts:
            return []
        if any(not text.strip() for text in texts):
            raise ValueError("Cannot embed empty text.")

        vectors = self._model.encode(
            list(texts),
            batch_size=batch_size,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [[float(value) for value in vector] for vector in vectors]

    def embed_one(self, text: str) -> list[float]:
        """Embed a single query or document."""
        return self.embed([text])[0]


_default_embedder: Embedder | None = None


def get_embedder() -> Embedder:
    """Return a process-wide cached embedder."""
    global _default_embedder
    if _default_embedder is None:
        _default_embedder = Embedder()
    return _default_embedder


__all__ = ["Embedder", "get_embedder"]

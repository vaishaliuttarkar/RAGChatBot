"""RAG Stage 3: Embedding.

Generate dense vector embeddings with a lightweight ONNX runtime
(``fastembed``) so the same code works locally and on serverless hosts
such as Vercel. The default model is ``all-MiniLM-L6-v2``.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Sequence

import numpy as np
from fastembed import TextEmbedding

from backend.config import PROJECT_ROOT, settings

logger = logging.getLogger(__name__)

# Display name -> FastEmbed/Hugging Face model ID.
_MODEL_ALIASES = {
    "all-MiniLM-L6-v2": "sentence-transformers/all-MiniLM-L6-v2",
}


def _resolve_model_name(model_name: str) -> str:
    """Map the short display name to the FastEmbed model ID."""
    return _MODEL_ALIASES.get(model_name, model_name)


class Embedder:
    """Thin wrapper around FastEmbed's ONNX ``TextEmbedding`` model."""

    def __init__(self, model_name: str | None = None, cache_dir: str | Path | None = None) -> None:
        self.model_name = model_name or settings.embedding_model
        if cache_dir is not None:
            self.cache_dir = Path(cache_dir)
            if not self.cache_dir.is_absolute():
                self.cache_dir = PROJECT_ROOT / self.cache_dir
        else:
            self.cache_dir = settings.embedding_runtime_cache()
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        logger.info(
            "Loading ONNX embedding model: %s (cache=%s)",
            _resolve_model_name(self.model_name),
            self.cache_dir,
        )
        self._model = TextEmbedding(
            model_name=_resolve_model_name(self.model_name),
            cache_dir=str(self.cache_dir),
        )
        self._dimension: int | None = None

    @property
    def dimension(self) -> int:
        """Return the embedding vector dimension (probed once)."""
        if self._dimension is None:
            self._dimension = len(self.embed_one("dimension probe"))
        return self._dimension

    def embed(self, texts: Sequence[str], *, batch_size: int = 32) -> list[list[float]]:
        """Embed a batch of documents/chunks."""
        if not texts:
            return []
        if any(not text.strip() for text in texts):
            raise ValueError("Cannot embed empty text.")

        vectors = self._model.embed(list(texts), batch_size=batch_size)
        result: list[list[float]] = []
        for vector in vectors:
            array = np.asarray(vector, dtype=np.float32)
            norm = float(np.linalg.norm(array))
            if norm > 0:
                array = array / norm
            result.append([float(value) for value in array])
        return result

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

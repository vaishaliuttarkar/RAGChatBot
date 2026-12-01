"""RAG Stage 4: Retrieval.

Embed a user query with the same model used for corpus chunks, retrieve
relevant chunks from ChromaDB, and return source-traceable results.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from backend.config import settings
from backend.ingestion.embedder import Embedder, get_embedder
from backend.vectorstore.chroma import VectorStore, get_vector_store

logger = logging.getLogger(__name__)


# Optional scheme-aware filters. Values are substrings matched in the raw query.
SCHEME_FILTERS: dict[str, str] = {
    "large cap": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
    "mid cap": "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
    "elss": "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
    "tax saver": "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
    "flexi cap": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
    "hdfc equity fund": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
    "amc": "https://groww.in/mutual-funds/amc/hdfc-mutual-funds",
    "fund house": "https://groww.in/mutual-funds/amc/hdfc-mutual-funds",
}


# Boilerplate tokens that appear across every scheme page. Removing them makes
# the lexical boost focus on the factual attribute being asked about.
LEXICAL_STOPWORDS = frozenset(
    {
        "what", "is", "are", "the", "of", "for", "and", "to", "in", "a", "an",
        "how", "much", "many", "does", "do", "can", "you", "tell", "me", "my",
        "please", "about", "scheme", "schemes", "fund", "funds", "hdfc", "mutual",
        "direct", "growth", "plan", "large", "cap", "mid", "elss", "tax", "saver",
        "flexi", "equity", "amc", "latest", "on", "with", "at", "this", "that",
    }
)

LEXICAL_BOOST = 0.4


def _lexical_overlap(query: str, text: str) -> float:
    """Return 0-1 overlap of meaningful query tokens present in chunk text."""
    query_tokens = {
        token
        for token in re.findall(r"[a-z0-9]+", query.lower())
        if token not in LEXICAL_STOPWORDS
    }
    if not query_tokens:
        return 0.0
    text_tokens = set(re.findall(r"[a-z0-9]+", text.lower()))
    matched = query_tokens & text_tokens
    return len(matched) / len(query_tokens)


@dataclass(frozen=True)
class RetrievedChunk:
    """A retrieved chunk with citation metadata."""

    chunk_id: str
    text: str
    url: str
    page_title: str
    chunk_index: int
    retrieved_at: str
    doc_id: str
    distance: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def similarity(self) -> float | None:
        """Convert Chroma cosine distance to a similarity-like score."""
        if self.distance is None:
            return None
        return 1.0 - self.distance


@dataclass(frozen=True)
class RetrievalResult:
    """Result of one retrieval request."""

    query: str
    chunks: tuple[RetrievedChunk, ...]
    found: bool
    reason: str = ""
    filter_url: str | None = None

    @property
    def context(self) -> str:
        """Build grounded context text for generation."""
        blocks: list[str] = []
        for chunk in self.chunks:
            blocks.append(
                f"[Source {chunk.chunk_id}]\n"
                f"Title: {chunk.page_title}\n"
                f"URL: {chunk.url}\n"
                f"Text: {chunk.text}"
            )
        return "\n\n".join(blocks)

    @property
    def primary_citation(self) -> dict[str, str] | None:
        """Return the first result's citation metadata."""
        if not self.chunks:
            return None
        return {"title": self.chunks[0].page_title, "url": self.chunks[0].url}


class RetrievalError(RuntimeError):
    """Raised when retrieval cannot be completed."""


def detect_scheme_filter(query: str) -> str | None:
    """Return an approved source URL if the query clearly names one scheme."""
    normalized = query.lower()
    for marker, url in SCHEME_FILTERS.items():
        if marker in normalized:
            if url in settings.approved_urls:
                return url
    return None


def _coerce_distance(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_chroma_result(raw: Mapping[str, Any]) -> tuple[RetrievedChunk, ...]:
    """Convert Chroma query output into typed chunks."""
    ids = (raw.get("ids") or [[]])[0]
    documents = (raw.get("documents") or [[]])[0]
    metadatas = (raw.get("metadatas") or [[]])[0]
    distances = (raw.get("distances") or [[]])[0]

    chunks: list[RetrievedChunk] = []
    for index, chunk_id in enumerate(ids or []):
        metadata = metadatas[index] if index < len(metadatas) else {}
        text = documents[index] if index < len(documents) else ""
        if not isinstance(metadata, dict):
            metadata = {}

        chunks.append(
            RetrievedChunk(
                chunk_id=str(chunk_id),
                text=str(text),
                url=str(metadata.get("url", "")),
                page_title=str(metadata.get("page_title", "")),
                chunk_index=int(metadata.get("chunk_index", 0) or 0),
                retrieved_at=str(metadata.get("retrieved_at", "")),
                doc_id=str(metadata.get("doc_id", "")),
                distance=_coerce_distance(
                    distances[index] if index < len(distances) else None
                ),
                metadata=dict(metadata),
            )
        )

    return tuple(chunks)


class Retriever:
    """Retrieve grounded chunks for a user query."""

    def __init__(
        self,
        embedder: Embedder | None = None,
        store: VectorStore | None = None,
        *,
        top_k: int | None = None,
        max_distance: float | None = 0.75,
        scheme_filtering: bool = True,
        lexical_boost: float = LEXICAL_BOOST,
    ) -> None:
        self.embedder = embedder or get_embedder()
        self.store = store or get_vector_store()
        self.top_k = top_k or settings.top_k
        self.max_distance = max_distance
        self.scheme_filtering = scheme_filtering
        self.lexical_boost = lexical_boost

        if self.top_k <= 0:
            raise ValueError("top_k must be greater than 0")

    def retrieve(self, query: str) -> RetrievalResult:
        """Retrieve relevant chunks for ``query``."""
        normalized_query = query.strip()
        if not normalized_query:
            return RetrievalResult(query=query, chunks=(), found=False, reason="empty_query")

        filter_url = detect_scheme_filter(normalized_query) if self.scheme_filtering else None
        where = {"url": filter_url} if filter_url else None

        # Fetch a wider candidate pool, then re-rank with lexical overlap so
        # attribute questions ("expense ratio", "exit load", "lock-in") surface
        # the chunk that literally names the attribute, not just the scheme.
        candidate_k = max(self.top_k * 5, 20)

        try:
            query_vector = self.embedder.embed_one(normalized_query)
            raw = self.store.query(query_vector, top_k=candidate_k, where=where)
            chunks = _parse_chroma_result(raw)
        except Exception as exc:
            logger.error("Retrieval failed: %s", type(exc).__name__)
            raise RetrievalError("Unable to retrieve approved-source information.") from exc

        if self.max_distance is not None:
            chunks = tuple(
                chunk
                for chunk in chunks
                if chunk.distance is None or chunk.distance <= self.max_distance
            )

        valid_chunks = tuple(
            chunk
            for chunk in chunks
            if chunk.text.strip() and chunk.url in settings.approved_urls
        )

        if self.lexical_boost > 0:
            ranked = sorted(
                valid_chunks,
                key=lambda chunk: (
                    (1.0 - (chunk.distance if chunk.distance is not None else 1.0))
                    + self.lexical_boost * _lexical_overlap(normalized_query, chunk.text),
                    -(chunk.distance if chunk.distance is not None else 1.0),
                ),
                reverse=True,
            )
            valid_chunks = tuple(ranked[: self.top_k])

        if not valid_chunks:
            return RetrievalResult(
                query=query,
                chunks=(),
                found=False,
                reason="no_relevant_approved_chunks",
                filter_url=filter_url,
            )

        logger.info(
            "Retrieved %s chunks for query (filter=%s)",
            len(valid_chunks),
            filter_url or "none",
        )
        return RetrievalResult(
            query=query,
            chunks=valid_chunks,
            found=True,
            filter_url=filter_url,
        )


_default_retriever: Retriever | None = None


def get_retriever() -> Retriever:
    """Return a process-wide cached retriever."""
    global _default_retriever
    if _default_retriever is None:
        _default_retriever = Retriever()
    return _default_retriever


__all__ = [
    "RetrievalError",
    "RetrievalResult",
    "RetrievedChunk",
    "Retriever",
    "detect_scheme_filter",
    "get_retriever",
]

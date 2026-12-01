"""RAG Stage 2: Chunking.

Split approved documents into retrievable chunks while preserving source
metadata for citation traceability.

Strategy chosen for this demo: recursive character/text splitting with overlap.

The splitter first tries natural boundaries (paragraphs, lines, sentences,
clauses, words) and only falls back to raw characters. Resulting pieces are
packed into chunks up to ``chunk_size`` characters, with ``chunk_overlap``
characters of trailing context carried into the next chunk.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from typing import Iterable, Sequence

from backend.config import settings
from backend.ingestion.loader import LoadedDocument

logger = logging.getLogger(__name__)

DEFAULT_CHUNK_SIZE = 700
DEFAULT_CHUNK_OVERLAP = 120
MIN_CHUNK_SIZE = 200
MAX_CHUNK_SIZE = 2000

SEPARATORS: tuple[str, ...] = (
    "\n\n",
    "\n",
    ". ",
    "? ",
    "! ",
    "; ",
    ", ",
    " ",
    "",
)


@dataclass(frozen=True)
class Chunk:
    """A retrievable chunk with source metadata."""

    chunk_id: str
    url: str
    page_title: str
    chunk_index: int
    retrieved_at: str
    text: str
    doc_id: str


class ChunkingError(ValueError):
    """Raised for invalid chunking configuration/input."""


def _validate_config(chunk_size: int, chunk_overlap: int) -> None:
    if chunk_size < MIN_CHUNK_SIZE:
        raise ChunkingError(f"chunk_size must be >= {MIN_CHUNK_SIZE}")
    if chunk_size > MAX_CHUNK_SIZE:
        raise ChunkingError(f"chunk_size must be <= {MAX_CHUNK_SIZE}")
    if chunk_overlap < 0:
        raise ChunkingError("chunk_overlap must be >= 0")
    if chunk_overlap >= chunk_size:
        raise ChunkingError("chunk_overlap must be < chunk_size")


def _slug(value: str, max_length: int = 40) -> str:
    """Create a stable, filesystem/vector-ID-friendly slug."""
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return (slug or "doc")[:max_length].rstrip("-")


def _hash(value: str, length: int = 10) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]


def _split_recursive(text: str, chunk_size: int, separators: Sequence[str] = SEPARATORS) -> list[str]:
    """Recursively split text into pieces no larger than ``chunk_size``."""
    if len(text) <= chunk_size:
        return [text] if text.strip() else []

    separator = next((sep for sep in separators if sep and sep in text), None)
    if separator is None:
        # No natural separator: split by character.
        return [text[i : i + chunk_size] for i in range(0, len(text), chunk_size)]

    pieces: list[str] = []
    raw_pieces = text.split(separator)
    for index, piece in enumerate(raw_pieces):
        value = piece if index == len(raw_pieces) - 1 else piece + separator
        if not value.strip():
            continue
        if len(value) <= chunk_size:
            pieces.append(value)
        else:
            pieces.extend(_split_recursive(value, chunk_size, separators))

    return pieces


def _tail_overlap(previous_text: str, overlap: int) -> str:
    """Return trailing context, preferring line/word boundaries."""
    if overlap <= 0 or len(previous_text) <= overlap:
        return previous_text if overlap > 0 else ""

    candidate = previous_text[-overlap:]

    line_break = candidate.find("\n")
    if 0 <= line_break < len(candidate) - 1:
        candidate = candidate[line_break + 1 :]

    word_break = candidate.find(" ")
    if 0 <= word_break < len(candidate) - 1:
        candidate = candidate[word_break + 1 :]

    return candidate.lstrip()


def _pack_pieces(pieces: Sequence[str], chunk_size: int, overlap: int) -> list[str]:
    """Pack recursive pieces into overlapping chunks."""
    chunks: list[str] = []
    current = ""

    for piece in pieces:
        candidate = f"{current}\n{piece}" if current else piece

        if len(candidate) <= chunk_size:
            current = candidate
            continue

        if current:
            chunks.append(current.strip())
            current = f"{_tail_overlap(current, overlap)}\n{piece}" if overlap else piece
            current = current.lstrip()
        else:
            chunks.append(piece[:chunk_size].strip())
            current = piece[chunk_size - overlap :] if overlap else ""

    if current.strip():
        chunks.append(current.strip())

    return [chunk for chunk in chunks if chunk]


def chunk_text(
    text: str,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[str]:
    """Chunk raw text using recursive character splitting with overlap."""
    _validate_config(chunk_size, chunk_overlap)

    normalized = re.sub(r"[ \t]+", " ", text.replace("\xa0", " ")).strip()
    if not normalized:
        return []

    pieces = _split_recursive(normalized, chunk_size)
    return _pack_pieces(pieces, chunk_size, chunk_overlap)


def chunk_document(
    document: LoadedDocument,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[Chunk]:
    """Chunk one loaded document and attach citation metadata."""
    doc_id = _slug(document.page_title) + "-" + _hash(document.url)
    base = _slug(document.page_title)

    chunks: list[Chunk] = []
    for index, text in enumerate(
        chunk_text(document.content, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    ):
        chunks.append(
            Chunk(
                chunk_id=f"{base}-{index:04d}",
                url=document.url,
                page_title=document.page_title,
                chunk_index=index,
                retrieved_at=document.retrieved_at,
                text=text,
                doc_id=doc_id,
            )
        )

    return chunks


def chunk_documents(
    documents: Iterable[LoadedDocument],
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[Chunk]:
    """Chunk multiple documents, preserving document/source boundaries."""
    return [
        chunk
        for document in documents
        for chunk in chunk_document(document, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    ]


def summarize_chunks(chunks: Sequence[Chunk]) -> dict[str, object]:
    """Return simple inspection statistics grouped by source URL."""
    by_url: dict[str, int] = {}
    for chunk in chunks:
        by_url[chunk.url] = by_url.get(chunk.url, 0) + 1

    lengths = [len(chunk.text) for chunk in chunks]
    return {
        "total_chunks": len(chunks),
        "chunks_by_url": by_url,
        "min_chars": min(lengths) if lengths else 0,
        "max_chars": max(lengths) if lengths else 0,
        "configured_chunk_size": settings.chunk_size if hasattr(settings, "chunk_size") else DEFAULT_CHUNK_SIZE,
        "strategy": "Recursive character/text splitting with overlap",
    }


__all__ = [
    "Chunk",
    "ChunkingError",
    "DEFAULT_CHUNK_SIZE",
    "DEFAULT_CHUNK_OVERLAP",
    "chunk_documents",
    "chunk_document",
    "chunk_text",
    "summarize_chunks",
]

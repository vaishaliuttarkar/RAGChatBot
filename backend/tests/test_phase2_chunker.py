"""Phase 2 tests for chunking metadata and behavior."""

from __future__ import annotations

import pytest

from backend.config import settings
from backend.ingestion.chunker import (
    ChunkingError,
    chunk_document,
    chunk_documents,
    chunk_text,
    summarize_chunks,
)
from backend.ingestion.loader import LoadedDocument


def make_document(index: int = 0, length: int = 2500) -> LoadedDocument:
    body = ("Expense ratio and minimum SIP details. " * (length // 40 + 1))[:length]
    return LoadedDocument(
        page_title=f"HDFC Test Fund {index}",
        url=tuple(settings.approved_urls)[index % len(settings.approved_urls)],
        content=body,
        retrieved_at="2026-12-01T00:00:00+00:00",
    )


def test_chunk_text_respects_chunk_size() -> None:
    chunks = chunk_text("word " * 1000, chunk_size=300, chunk_overlap=50)
    assert len(chunks) > 1
    assert all(0 < len(chunk) <= 300 for chunk in chunks)


def test_chunk_text_empty_input() -> None:
    assert chunk_text("") == []
    assert chunk_text("   \n\n") == []


def test_invalid_chunking_config() -> None:
    with pytest.raises(ChunkingError):
        chunk_text("some text", chunk_size=100, chunk_overlap=10)
    with pytest.raises(ChunkingError):
        chunk_text("some text", chunk_size=500, chunk_overlap=500)


def test_chunk_document_metadata() -> None:
    document = make_document(0)
    chunks = chunk_document(document, chunk_size=500, chunk_overlap=80)

    assert len(chunks) > 1
    for i, chunk in enumerate(chunks):
        assert chunk.chunk_index == i
        assert chunk.url == document.url
        assert chunk.page_title == document.page_title
        assert chunk.retrieved_at == document.retrieved_at
        assert chunk.text.strip()
        assert len(chunk.text) <= 500
        assert chunk.chunk_id.startswith("hdfc-test-fund-0-")


def test_chunk_documents_all_sources() -> None:
    documents = [make_document(i) for i in range(5)]
    chunks = chunk_documents(documents, chunk_size=700, chunk_overlap=120)

    summary = summarize_chunks(chunks)
    assert summary["total_chunks"] == len(chunks)
    assert len(summary["chunks_by_url"]) == 5  # type: ignore[arg-type]

    ids = [chunk.chunk_id for chunk in chunks]
    assert len(ids) == len(set(ids)), "chunk IDs must be unique"

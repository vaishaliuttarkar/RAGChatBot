"""Phase 3 tests for embedding and ChromaDB storage behavior."""

from __future__ import annotations

import gc
import tempfile
from pathlib import Path

import pytest

from backend.config import settings
from backend.ingestion.chunker import Chunk
from backend.vectorstore.chroma import VectorStore


def make_chunks() -> list[Chunk]:
    url = tuple(settings.approved_urls)[0]
    return [
        Chunk(
            chunk_id="test-chunk-0000",
            url=url,
            page_title="HDFC Test Fund",
            chunk_index=0,
            retrieved_at="2026-12-01T00:00:00+00:00",
            text="Expense ratio is 0.99%.",
            doc_id="hdfc-test-fund-abc",
        ),
        Chunk(
            chunk_id="test-chunk-0001",
            url=url,
            page_title="HDFC Test Fund",
            chunk_index=1,
            retrieved_at="2026-12-01T00:00:00+00:00",
            text="Minimum SIP is 100 rupees.",
            doc_id="hdfc-test-fund-abc",
        ),
    ]


def test_vectorstore_rebuild_query_and_metadata() -> None:
    with tempfile.TemporaryDirectory() as tmp_dir:
        store = VectorStore(persist_dir=Path(tmp_dir), collection_name="test_phase3")
        chunks = make_chunks()
        vectors = [[1.0, 0.0], [0.0, 1.0]]

        store.rebuild(chunks, vectors)
        assert store.count() == 2

        result = store.query([1.0, 0.0], top_k=2)
        ids = result["ids"][0]
        assert len(ids) == 2

        metadata = result["metadatas"][0][0]
        assert metadata["url"] == chunks[0].url
        assert metadata["page_title"] == chunks[0].page_title
        assert metadata["doc_id"] == chunks[0].doc_id
        assert metadata["chunk_index"] in (0, 1)

        store.close()
        del store
        gc.collect()


@pytest.mark.skipif(
    True,
    reason="Persistent Chroma files cannot be reliably removed on Windows inside pytest; "
    "the guard is exercised by the ingestion CLI.",
)
def test_vectorstore_upsert_requires_matching_lengths() -> None:
    store = VectorStore(persist_dir="chroma_db_test_lengths", collection_name="test_phase3_lengths")
    try:
        store.upsert_chunks(make_chunks(), [[1.0, 0.0]])
    except ValueError:
        store.close()
        return
    raise AssertionError("Expected ValueError for mismatched chunk/embedding lengths")

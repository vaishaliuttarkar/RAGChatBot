"""Phase 4 tests for retrieval behavior."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from backend.config import settings
from backend.rag.retriever import (
    RetrievalError,
    Retriever,
    _lexical_overlap,
    detect_scheme_filter,
)


APPROVED_URL = tuple(settings.approved_urls)[0]


class FakeEmbedder:
    def embed_one(self, text: str) -> list[float]:
        return [1.0, 0.0]


class FakeStore:
    def __init__(self, raw: dict) -> None:
        self.raw = raw
        self.last_kwargs: dict = {}

    def query(self, embedding, **kwargs) -> dict:
        self.last_kwargs = kwargs
        return self.raw


def chroma_result(chunk_id: str = "test-0000", distance: float = 0.2) -> dict:
    return {
        "ids": [[chunk_id]],
        "documents": [["Expense ratio is 0.99%."]],
        "metadatas": [
            [
                {
                    "url": APPROVED_URL,
                    "page_title": "HDFC Test Fund",
                    "chunk_index": 0,
                    "retrieved_at": "2026-12-01T00:00:00+00:00",
                    "doc_id": "hdfc-test-fund",
                }
            ]
        ],
        "distances": [[distance]],
    }


def test_lexical_overlap_focuses_on_attribute_tokens() -> None:
    query = "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
    assert _lexical_overlap(query, "Expense ratio 0.99% Rating 4") == 1.0
    assert _lexical_overlap(query, "Minimum SIP is 100 rupees.") == 0.0


def test_detect_scheme_filter() -> None:
    assert detect_scheme_filter("expense ratio of HDFC large cap fund").endswith(
        "hdfc-large-cap-fund-direct-growth"
    )
    assert detect_scheme_filter("ELSS lock-in").endswith(
        "hdfc-elss-tax-saver-fund-direct-plan-growth"
    )
    assert detect_scheme_filter("about the AMC") is None or detect_scheme_filter("about the AMC").endswith(
        "hdfc-mutual-funds"
    )


def test_retriever_returns_source_metadata() -> None:
    store = FakeStore(chroma_result())
    retriever = Retriever(embedder=FakeEmbedder(), store=store)  # type: ignore[arg-type]

    result = retriever.retrieve("expense ratio of HDFC Large Cap Fund")

    assert result.found is True
    assert len(result.chunks) == 1
    assert result.chunks[0].url == APPROVED_URL
    assert result.chunks[0].page_title == "HDFC Test Fund"
    assert result.primary_citation == {"title": "HDFC Test Fund", "url": APPROVED_URL}
    assert "Source test-0000" in result.context


def test_retriever_applies_scheme_filter() -> None:
    store = FakeStore(chroma_result())
    retriever = Retriever(embedder=FakeEmbedder(), store=store)  # type: ignore[arg-type]

    retriever.retrieve("ELSS lock-in period")

    assert store.last_kwargs["where"] == {
        "url": "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth"
    }


def test_retriever_empty_query() -> None:
    store = FakeStore(chroma_result())
    retriever = Retriever(embedder=FakeEmbedder(), store=store)  # type: ignore[arg-type]

    result = retriever.retrieve("   ")

    assert result.found is False
    assert result.reason == "empty_query"


def test_retriever_filters_far_results() -> None:
    store = FakeStore(chroma_result(distance=0.95))
    retriever = Retriever(embedder=FakeEmbedder(), store=store, max_distance=0.75)  # type: ignore[arg-type]

    result = retriever.retrieve("expense ratio")

    assert result.found is False
    assert result.reason == "no_relevant_approved_chunks"


def test_retriever_ignores_unapproved_source() -> None:
    raw = chroma_result()
    raw["metadatas"][0][0]["url"] = "https://example.com/fake"
    store = FakeStore(raw)
    retriever = Retriever(embedder=FakeEmbedder(), store=store)  # type: ignore[arg-type]

    result = retriever.retrieve("expense ratio")

    assert result.found is False


def test_retriever_wraps_store_errors() -> None:
    class BrokenStore:
        def query(self, *args, **kwargs):
            raise RuntimeError("boom")

    retriever = Retriever(embedder=FakeEmbedder(), store=BrokenStore())  # type: ignore[arg-type]

    with pytest.raises(RetrievalError):
        retriever.retrieve("expense ratio")

"""Phase 1 tests for loader allowlist and graceful failure behavior."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from backend.config import settings
from backend.ingestion.loader import (
    DocumentLoadError,
    LoadedDocument,
    UnapprovedSourceError,
    load_document,
    load_documents,
    validate_approved_urls,
)


def test_approved_url_validation() -> None:
    urls = tuple(settings.approved_urls)
    assert validate_approved_urls(urls) == urls


def test_unapproved_url_validation() -> None:
    with pytest.raises(UnapprovedSourceError):
        validate_approved_urls(["https://example.com/fake"])


def test_load_document_rejects_unapproved_url_before_fetch() -> None:
    with patch("backend.ingestion.loader.httpx.get") as mocked_get:
        with pytest.raises(UnapprovedSourceError):
            load_document("https://example.com/fake")
    mocked_get.assert_not_called()


def test_load_documents_skips_failed_source_and_continues() -> None:
    approved = tuple(settings.approved_urls)
    good = LoadedDocument(
        page_title="Good source",
        url=approved[0],
        content="x" * 500,
        retrieved_at="2026-01-01T00:00:00+00:00",
    )

    def fake_load(url: str, **kwargs) -> LoadedDocument:
        if url == approved[0]:
            return good
        raise DocumentLoadError("simulated failure")

    with patch("backend.ingestion.loader.load_document", side_effect=fake_load):
        docs = load_documents(approved[:2], continue_on_error=True)

    assert docs == [good]


def test_load_documents_strict_raises_on_failure() -> None:
    approved = tuple(settings.approved_urls)
    with patch(
        "backend.ingestion.loader.load_document",
        side_effect=DocumentLoadError("simulated failure"),
    ):
        with pytest.raises(DocumentLoadError):
            load_documents(approved[:1], continue_on_error=False)

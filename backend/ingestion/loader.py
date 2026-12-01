"""RAG Stage 1: Loading.

Fetch and extract clean text from the approved Groww pages only.

This module deliberately does not crawl, follow links, or read any URL that is
not present in ``settings.approved_urls``. It returns structured documents
with citation metadata for downstream chunking and generation.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable, Sequence

import httpx
from bs4 import BeautifulSoup

from backend.config import SOURCE_NAMES_BY_URL, settings

logger = logging.getLogger(__name__)

NOISE_SELECTORS = (
    "script",
    "style",
    "noscript",
    "svg",
    "nav",
    "header",
    "footer",
    "aside",
    "form",
    "iframe",
)

CONTENT_SELECTORS = (
    "main",
    "article",
    '[role="main"]',
    ".content",
    "#content",
    "body",
)

NAV_START_MARKERS = (
    "Pricing Brokerage and charges",
    "Brokerage and charges",
    "Mutual Funds Invest in Mutual Funds",
    "Intraday Monitor top intraday performers",
    "Stocks Invest in Stocks",
)

SCHEME_START_MARKERS = (
    "Equity Large Cap",
    "Equity Flexi Cap",
    "Equity ELSS",
    "Equity Mid Cap",
    "Very High Risk",
    "NAV: ",
    "HDFC Mutual Fund\nAUM",
)

AMC_START_MARKERS = ("HDFC Mutual Fund\nAUM",)

NAV_END_MARKERS = (
    "Also Read",
    "Related",
    "Explore Groww",
    "Groww News",
    "Popular Articles",
    "Unlike other fund categories",
)


@dataclass(frozen=True)
class LoadedDocument:
    """A cleaned document loaded from an approved source."""

    page_title: str
    url: str
    content: str
    retrieved_at: str


class UnapprovedSourceError(ValueError):
    """Raised when a caller tries to load a URL outside the approved corpus."""


class DocumentLoadError(RuntimeError):
    """Raised when an approved page cannot be fetched or parsed."""


def _is_approved_url(url: str) -> bool:
    """Return True only for exact matches in the approved URL allowlist."""
    return url in settings.approved_urls


def validate_approved_urls(urls: Iterable[str]) -> tuple[str, ...]:
    """Validate URLs against the allowlist before any network access.

    The order of ``urls`` is preserved. Duplicates are removed. An empty
    iterable means "all approved sources" when used by :func:`load_documents`.
    """
    result: list[str] = []
    seen: set[str] = set()
    for url in urls:
        if not _is_approved_url(url):
            raise UnapprovedSourceError(f"URL is not in approved corpus: {url}")
        if url not in seen:
            result.append(url)
            seen.add(url)
    return tuple(result)


def _clean_text(text: str) -> str:
    """Normalize whitespace while preserving readable separators."""
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\s*\n\s*", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_title(soup: BeautifulSoup, fallback: str) -> str:
    """Extract a useful page title from HTML metadata or fallback config."""
    if soup.title and soup.title.get_text(strip=True):
        return soup.title.get_text(" ", strip=True)

    meta_title = soup.find("meta", attrs={"property": "og:title"})
    if meta_title and meta_title.get("content"):
        return str(meta_title["content"]).strip()

    return fallback


def _extract_content(soup: BeautifulSoup) -> str:
    """Extract main visible text and remove obvious navigation/noise."""
    for element in soup.select(", ".join(NOISE_SELECTORS)):
        element.decompose()

    root = None
    for selector in CONTENT_SELECTORS:
        root = soup.select_one(selector)
        if root and len(root.get_text(" ", strip=True)) > 200:
            break
        root = None

    text = _clean_text(root.get_text("\n", strip=True) if root else soup.get_text("\n", strip=True))

    # Groww pages contain a large global nav before the scheme content. Prefer a
    # scheme-specific marker; if absent (e.g. AMC overview), use the latest nav
    # marker instead.
    start = 0
    scheme_positions = [text.find(marker) for marker in SCHEME_START_MARKERS]
    if not any(pos >= 0 for pos in scheme_positions):
        scheme_positions = [text.find(marker) for marker in AMC_START_MARKERS]
    scheme_positions = [pos for pos in scheme_positions if pos >= 0]
    if scheme_positions:
        start = min(scheme_positions)
    else:
        for marker in NAV_START_MARKERS:
            idx = text.find(marker)
            if idx >= 0:
                start = max(start, idx + len(marker))

    end = len(text)
    for marker in NAV_END_MARKERS:
        idx = text.find(marker, start)
        if idx >= 0:
            end = min(end, idx)

    if end - start > 500:
        text = text[start:end].strip()

    return _clean_text(text)


def _fetch_html(
    url: str,
    *,
    timeout: float,
    retries: int,
    backoff_seconds: float,
) -> str:
    """Fetch one approved URL with a simple retry policy."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml",
    }

    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            response = httpx.get(
                url,
                headers=headers,
                timeout=timeout,
                follow_redirects=True,
            )
            response.raise_for_status()
            return response.text
        except Exception as exc:  # network/HTTP errors are retried below
            last_error = exc
            logger.warning("Fetch attempt %s/%s failed for %s", attempt, retries, url)
            if attempt < retries:
                time.sleep(backoff_seconds * (2 ** (attempt - 1)))

    raise DocumentLoadError(f"Failed to fetch approved source after {retries} attempts: {url}") from last_error


def load_document(
    url: str,
    *,
    timeout: float = 30.0,
    retries: int = 2,
    backoff_seconds: float = 1.0,
) -> LoadedDocument:
    """Load and clean a single approved URL.

    Only exact matches in the approved allowlist are accepted. No links or
    internal pages are followed.
    """
    if not _is_approved_url(url):
        raise UnapprovedSourceError(f"URL is not in approved corpus: {url}")

    html = _fetch_html(url, timeout=timeout, retries=retries, backoff_seconds=backoff_seconds)
    soup = BeautifulSoup(html, "html.parser")

    content = _extract_content(soup)
    if len(content) < 200:
        raise DocumentLoadError(f"Extracted content too short for approved source: {url}")

    return LoadedDocument(
        page_title=_extract_title(soup, SOURCE_NAMES_BY_URL.get(url, url)),
        url=url,
        content=content,
        retrieved_at=datetime.now(timezone.utc).isoformat(),
    )


def load_documents(
    urls: Sequence[str] | None = None,
    *,
    timeout: float = 30.0,
    retries: int = 2,
    backoff_seconds: float = 1.0,
    continue_on_error: bool = True,
) -> list[LoadedDocument]:
    """Load approved URLs into structured documents.

    Args:
        urls: Optional subset of approved URLs. ``None`` means all 5.
        timeout: Per-request timeout in seconds.
        retries: Number of attempts per URL.
        backoff_seconds: Initial exponential backoff between retries.
        continue_on_error: If True, skip failed sources and return the rest.

    Returns:
        A list of cleaned documents. Source failures are logged, not fatal when
        ``continue_on_error`` is True.
    """
    selected = (
        tuple(settings.approved_urls)
        if urls is None
        else validate_approved_urls(urls)
    )

    documents: list[LoadedDocument] = []
    for url in selected:
        try:
            documents.append(
                load_document(
                    url,
                    timeout=timeout,
                    retries=retries,
                    backoff_seconds=backoff_seconds,
                )
            )
            logger.info("Loaded source: %s", url)
        except Exception as exc:
            logger.error("Skipping source due to load error: %s | %s", url, type(exc).__name__)
            if not continue_on_error:
                raise

    if not documents:
        raise DocumentLoadError("No approved documents could be loaded.")
    return documents


__all__ = [
    "LoadedDocument",
    "DocumentLoadError",
    "UnapprovedSourceError",
    "load_document",
    "load_documents",
    "validate_approved_urls",
]

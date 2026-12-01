"""Application configuration for the Mutual Fund FAQ Assistant.

Loads environment variables, defines the approved corpus allowlist, and
exposes shared settings for the RAG pipeline and API.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Load .env from project root when present.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def _get_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer, got: {value!r}") from exc


@dataclass(frozen=True)
class Source:
    """An approved corpus source."""

    name: str
    url: str


APPROVED_SOURCES: tuple[Source, ...] = (
    Source(
        name="AMC overview — HDFC Mutual Fund",
        url="https://groww.in/mutual-funds/amc/hdfc-mutual-funds",
    ),
    Source(
        name="Large Cap — HDFC Large Cap Fund Direct Growth",
        url="https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
    ),
    Source(
        name="Flexi Cap — HDFC Flexi Cap Direct Plan Growth",
        url="https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
    ),
    Source(
        name="ELSS — HDFC ELSS Tax Saver Fund Direct Plan Growth",
        url="https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
    ),
    Source(
        name="Mid Cap — HDFC Mid Cap Fund Direct Growth",
        url="https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
    ),
)

APPROVED_URLS: frozenset[str] = frozenset(source.url for source in APPROVED_SOURCES)
SOURCE_NAMES_BY_URL: dict[str, str] = {source.url: source.name for source in APPROVED_SOURCES}


@dataclass(frozen=True)
class Settings:
    """Runtime settings loaded from environment variables."""

    # Secrets / external services
    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", ""))
    groq_model: str = field(default_factory=lambda: os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b"))

    # Chunking (Phase 2)
    chunk_size: int = field(default_factory=lambda: _get_int("CHUNK_SIZE", 700))
    chunk_overlap: int = field(default_factory=lambda: _get_int("CHUNK_OVERLAP", 120))

    # Embeddings / vector store
    embedding_model: str = field(
        default_factory=lambda: os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    )
    chroma_persist_dir: str = field(
        default_factory=lambda: os.getenv("CHROMA_PERSIST_DIR", "./chroma_db")
    )
    chroma_collection_name: str = field(
        default_factory=lambda: os.getenv("CHROMA_COLLECTION_NAME", "mf_faq")
    )
    top_k: int = field(default_factory=lambda: _get_int("TOP_K", 4))

    # API / app
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))
    backend_host: str = field(default_factory=lambda: os.getenv("BACKEND_HOST", "0.0.0.0"))
    backend_port: int = field(default_factory=lambda: _get_int("BACKEND_PORT", 8000))
    frontend_origin: str = field(
        default_factory=lambda: os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
    )

    # Response constraints
    max_answer_sentences: int = 3
    require_single_citation: bool = True
    freshness_prefix: str = "Last updated from sources: "

    # Safety / scope
    approved_sources: tuple[Source, ...] = APPROVED_SOURCES
    approved_urls: frozenset[str] = APPROVED_URLS

    def chroma_path(self) -> Path:
        """Return the Chroma persistence directory as an absolute path."""
        path = Path(self.chroma_persist_dir)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        return path

    def validate(self) -> None:
        """Validate required runtime settings.

        The Groq API key is required for generation, but not for ingestion-only
        workflows. Call this before serving API requests that use the LLM.
        """
        if not self.groq_api_key:
            raise ValueError("GROQ_API_KEY is required. Set it in .env or the environment.")
        if self.top_k <= 0:
            raise ValueError("TOP_K must be greater than 0.")
        if self.chunk_size < 200 or self.chunk_size > 2000:
            raise ValueError("CHUNK_SIZE must be between 200 and 2000.")
        if self.chunk_overlap < 0 or self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be >= 0 and < CHUNK_SIZE.")


def get_settings() -> Settings:
    """Create settings from the current environment."""
    return Settings()


def configure_logging(level: str | None = None) -> None:
    """Configure application logging.

    Avoid logging raw user input in API handlers; PII may be present.
    """
    log_level = (level or os.getenv("LOG_LEVEL", "INFO")).upper()
    logging.basicConfig(
        level=getattr(logging, log_level, logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )


settings = get_settings()

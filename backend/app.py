"""FastAPI application entrypoint for the Mutual Fund FAQ Assistant.

Phase 7 exposes the guarded RAG pipeline through three endpoints:

- ``GET  /api/health``  — configuration and index readiness.
- ``POST /api/chat``    — question answering (guardrails -> retrieval ->
  generation -> validation are applied inside :class:`Generator`).
- ``POST /api/ingest``  — optional, localhost-only demo ingestion trigger.

Request and error paths deliberately avoid logging or echoing raw user input;
PII may be present in a question.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AliasChoices, BaseModel, Field

from backend.config import PROJECT_ROOT, configure_logging, settings
from backend.rag.generator import GeneratedAnswer, GenerationError, Generator, get_generator
from backend.rag.retriever import RetrievalError
from backend.scripts.ingest import build_index
from backend.vectorstore.chroma import VectorStore, get_vector_store

configure_logging(settings.log_level)

logger = logging.getLogger(__name__)

app = FastAPI(title="Mutual Fund FAQ Assistant", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

LOCAL_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
FRONTEND_DIR = PROJECT_ROOT / "frontend"


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class Citation(BaseModel):
    """One approved source citation."""

    title: str
    url: str


class ChatRequest(BaseModel):
    """A factual question. ``query`` is accepted as a compatibility alias."""

    question: str = Field(
        default="",
        validation_alias=AliasChoices("question", "query"),
        max_length=1000,
        description="Factual question about the approved HDFC Mutual Fund sources.",
    )


class ChatResponse(BaseModel):
    """Structured user-facing answer."""

    answer: str
    citation: Citation
    last_updated_from_sources: str
    type: str
    freshness_line: str

    @classmethod
    def from_answer(cls, result: GeneratedAnswer) -> "ChatResponse":
        return cls(
            answer=result.answer,
            citation=Citation(**result.citation),
            last_updated_from_sources=result.last_updated_from_sources,
            type=result.type,
            freshness_line=f"{settings.freshness_prefix}{result.last_updated_from_sources}",
        )


class HealthResponse(BaseModel):
    """Service configuration and readiness report."""

    status: str
    ready: bool
    app_env: str
    groq_model: str
    embedding_model: str
    chroma_collection_name: str
    approved_sources: int
    vector_count: int
    groq_configured: bool


class IngestRequest(BaseModel):
    """Options for the demo ingestion trigger."""

    rebuild: bool = True
    strict: bool = False
    timeout: float = Field(default=30.0, gt=0, le=120)
    retries: int = Field(default=2, ge=1, le=5)
    chunk_size: int | None = Field(default=None, ge=200, le=2000)
    chunk_overlap: int | None = Field(default=None, ge=0, le=1000)


class IngestResponse(BaseModel):
    """Summary of a completed ingestion run."""

    status: str
    documents_loaded: int
    chunks_created: int
    vector_count: int
    embedding_model: str
    collection: str


# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------


def get_chat_generator() -> Generator:
    """Return the shared generator (overridable in tests)."""
    return get_generator()


def get_store() -> VectorStore:
    """Return the shared vector store (overridable in tests)."""
    return get_vector_store()


# ---------------------------------------------------------------------------
# Error handling — no raw input or secret values in responses/logs
# ---------------------------------------------------------------------------


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return a sanitized 422 without echoing raw request values."""
    errors = [
        {
            "loc": [str(part) for part in error.get("loc", ())],
            "type": str(error.get("type", "")),
            "msg": str(error.get("msg", "")),
        }
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": "Invalid request payload.", "errors": errors})


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    """Serve the chat UI (zero-build static frontend)."""
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/health")
def health(store: VectorStore = Depends(get_store)) -> HealthResponse:
    """Report configuration and whether the service can answer questions."""
    try:
        vector_count = store.count()
        index_ok = True
    except Exception as exc:
        logger.error("Vector store health check failed: %s", type(exc).__name__)
        vector_count = 0
        index_ok = False

    groq_configured = bool(settings.groq_api_key)
    ready = index_ok and vector_count > 0 and groq_configured
    return HealthResponse(
        status="ok" if ready else "degraded",
        ready=ready,
        app_env=settings.app_env,
        groq_model=settings.groq_model,
        embedding_model=settings.embedding_model,
        chroma_collection_name=settings.chroma_collection_name,
        approved_sources=len(settings.approved_sources),
        vector_count=vector_count,
        groq_configured=groq_configured,
    )


@app.get("/health", include_in_schema=False)
def health_alias(store: VectorStore = Depends(get_store)) -> HealthResponse:
    """Alias used by some deployment platforms' health probes."""
    return health(store)


@app.post("/api/chat")
def chat(
    payload: ChatRequest,
    generator: Generator = Depends(get_chat_generator),
) -> ChatResponse:
    """Answer a factual question using the guarded RAG pipeline."""
    try:
        result = generator.generate(payload.question)
    except RetrievalError as exc:
        logger.error("Chat retrieval failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Approved source index is unavailable. Run ingestion first.",
        ) from exc
    except GenerationError as exc:
        logger.error("Chat generation failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Answer generation is temporarily unavailable.",
        ) from exc
    except Exception as exc:
        logger.error("Chat request failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unexpected server error.",
        ) from exc

    return ChatResponse.from_answer(result)


def _ensure_local_ingest(request: Request) -> None:
    """Restrict ingestion to localhost and an optional shared token."""
    if os.getenv("VERCEL") or os.getenv("VERCEL_ENV"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ingestion is disabled in serverless deployments.",
        )

    client_host = request.client.host if request.client else ""
    if client_host not in LOCAL_HOSTS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ingestion is only available from localhost.",
        )

    token = os.getenv("INGEST_TOKEN", "")
    if token and request.headers.get("x-ingest-token") != token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing ingestion token.",
        )


@app.post("/api/ingest")
def ingest(payload: IngestRequest, request: Request) -> IngestResponse:
    """Rebuild the index from the five approved URLs (local demo only)."""
    _ensure_local_ingest(request)

    try:
        summary = build_index(
            timeout=payload.timeout,
            retries=payload.retries,
            strict=payload.strict,
            rebuild=payload.rebuild,
            chunk_size=payload.chunk_size,
            chunk_overlap=payload.chunk_overlap,
        )
    except Exception as exc:
        logger.error("Ingestion failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Ingestion failed. Check backend logs for details.",
        ) from exc

    return IngestResponse(
        status="ok",
        documents_loaded=int(summary["documents"]),
        chunks_created=int(summary["chunks"]),
        vector_count=int(summary["vector_count"]),
        embedding_model=str(summary["embedding_model"]),
        collection=str(summary["collection"]),
    )


app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


__all__ = [
    "app",
    "ChatRequest",
    "ChatResponse",
    "Citation",
    "HealthResponse",
    "IngestRequest",
    "IngestResponse",
    "get_chat_generator",
    "get_store",
]

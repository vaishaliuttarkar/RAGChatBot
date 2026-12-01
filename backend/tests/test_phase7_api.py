"""Phase 7 tests for the FastAPI contract and error handling."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient

from backend import app as app_module
from backend.app import app, get_chat_generator, get_store
from backend.config import settings
from backend.rag.generator import GeneratedAnswer, GenerationError
from backend.rag.retriever import RetrievalError

APPROVED_URL = tuple(settings.approved_urls)[0]


class FakeStore:
    def __init__(self, count: int = 157, raises: bool = False) -> None:
        self._count = count
        self._raises = raises

    def count(self) -> int:
        if self._raises:
            raise RuntimeError("index unavailable")
        return self._count


class FakeGenerator:
    def __init__(self, result: GeneratedAnswer | None = None, error: Exception | None = None) -> None:
        self.result = result or GeneratedAnswer(
            answer="The expense ratio is 0.99%.",
            citation={"title": "HDFC Test Fund", "url": APPROVED_URL},
            last_updated_from_sources="2026-12-01",
            type="factual",
        )
        self.error = error
        self.calls: list[str] = []

    def generate(self, query: str) -> GeneratedAnswer:
        self.calls.append(query)
        if self.error:
            raise self.error
        return self.result


def make_client(**kwargs: Any) -> TestClient:
    return TestClient(app, client=("127.0.0.1", 51234), **kwargs)


@pytest.fixture(autouse=True)
def clear_overrides() -> Iterator[None]:
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def test_health_reports_readiness() -> None:
    app.dependency_overrides[get_store] = lambda: FakeStore()

    response = make_client().get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["ready"] is True
    assert body["vector_count"] == 157
    assert body["groq_configured"] is True
    assert body["embedding_model"] == "all-MiniLM-L6-v2"
    assert body["groq_model"] == "qwen/qwen3.8-27b"
    assert body["chroma_collection_name"] == "mf_faq"
    assert body["approved_sources"] == 5


def test_health_degraded_when_index_or_key_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    app.dependency_overrides[get_store] = lambda: FakeStore(raises=True)
    monkeypatch.setattr(app_module, "settings", replace(settings, groq_api_key=""))

    response = make_client().get("/api/health")

    body = response.json()
    assert body["status"] == "degraded"
    assert body["ready"] is False
    assert body["vector_count"] == 0
    assert body["groq_configured"] is False


def test_chat_returns_structured_response() -> None:
    fake = FakeGenerator()
    app.dependency_overrides[get_chat_generator] = lambda: fake

    response = make_client().post("/api/chat", json={"question": "What is the expense ratio?"})

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "The expense ratio is 0.99%."
    assert body["citation"] == {"title": "HDFC Test Fund", "url": APPROVED_URL}
    assert body["last_updated_from_sources"] == "2026-12-01"
    assert body["freshness_line"] == "Last updated from sources: 2026-12-01"
    assert body["type"] == "factual"
    assert fake.calls == ["What is the expense ratio?"]


def test_chat_accepts_query_alias_and_empty_question() -> None:
    fake = FakeGenerator()
    app.dependency_overrides[get_chat_generator] = lambda: fake

    client = make_client()
    assert client.post("/api/chat", json={"query": "expense ratio"}).status_code == 200
    assert client.post("/api/chat", json={}).status_code == 200
    assert fake.calls == ["expense ratio", ""]


@pytest.mark.parametrize(
    ("answer_type", "answer"),
    [
        ("refusal_advice", "I cannot provide investment advice."),
        ("not_found", "I could not find this information in the approved sources."),
        ("validation_fallback", "This answer could not be verified."),
        ("refusal_pii", "I cannot process personal information."),
    ],
)
def test_chat_passes_through_non_factual_types(answer_type: str, answer: str) -> None:
    result = GeneratedAnswer(
        answer=answer,
        citation={"title": "HDFC Mutual Fund", "url": APPROVED_URL},
        last_updated_from_sources="2026-12-01",
        type=answer_type,
    )
    app.dependency_overrides[get_chat_generator] = lambda: FakeGenerator(result=result)

    response = make_client().post("/api/chat", json={"question": "anything"})

    assert response.status_code == 200
    assert response.json()["type"] == answer_type


def test_chat_maps_generation_and_retrieval_errors() -> None:
    app.dependency_overrides[get_chat_generator] = lambda: FakeGenerator(error=GenerationError("boom"))
    gen_response = make_client().post("/api/chat", json={"question": "expense ratio"})
    assert gen_response.status_code == 502
    assert "boom" not in gen_response.text

    app.dependency_overrides[get_chat_generator] = lambda: FakeGenerator(error=RetrievalError("boom"))
    ret_response = make_client().post("/api/chat", json={"question": "expense ratio"})
    assert ret_response.status_code == 503
    assert "boom" not in ret_response.text


def test_validation_errors_do_not_echo_raw_input() -> None:
    secret = "ABCDE1234F"
    response = make_client().post("/api/chat", json={"question": f"PAN {secret} " + "x" * 1100})

    assert response.status_code == 422
    assert secret not in response.text
    assert response.json()["detail"] == "Invalid request payload."


def test_ingest_is_local_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INGEST_TOKEN", raising=False)
    remote_client = TestClient(app, client=("8.8.8.8", 51234))

    response = remote_client.post("/api/ingest", json={})

    assert response.status_code == 403
    assert "localhost" in response.json()["detail"]


def test_ingest_token_and_response(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INGEST_TOKEN", "local-demo-token")
    monkeypatch.setattr(
        app_module,
        "build_index",
        lambda **kwargs: {
            "documents": 5,
            "chunks": 157,
            "embedding_model": "all-MiniLM-L6-v2",
            "collection": "mf_faq",
            "vector_count": 157,
        },
    )
    client = make_client()

    unauthorized = client.post("/api/ingest", json={})
    assert unauthorized.status_code == 401

    authorized = client.post(
        "/api/ingest",
        json={"rebuild": True, "strict": False},
        headers={"X-Ingest-Token": "local-demo-token"},
    )
    assert authorized.status_code == 200
    body = authorized.json()
    assert body["documents_loaded"] == 5
    assert body["chunks_created"] == 157
    assert body["vector_count"] == 157
    assert body["collection"] == "mf_faq"


def test_cors_allows_configured_frontend_origin() -> None:
    response = make_client().options(
        "/api/chat",
        headers={
            "Origin": settings.frontend_origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == settings.frontend_origin

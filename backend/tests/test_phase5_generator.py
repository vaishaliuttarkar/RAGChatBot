"""Phase 5 tests for grounded generation and structured answers."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from backend.config import settings
from backend.rag.generator import Generator
from backend.rag.retriever import RetrievalResult, RetrievedChunk


APPROVED_URL = tuple(settings.approved_urls)[0]


def make_retrieval(found: bool = True) -> RetrievalResult:
    chunk = RetrievedChunk(
        chunk_id="test-0000",
        text="Expense ratio is 0.99% and minimum SIP is 100 rupees.",
        url=APPROVED_URL,
        page_title="HDFC Test Fund",
        chunk_index=0,
        retrieved_at="2026-12-01T10:00:00+00:00",
        doc_id="hdfc-test-fund",
        distance=0.2,
        metadata={},
    )
    return RetrievalResult(
        query="expense ratio",
        chunks=(chunk,) if found else (),
        found=found,
        reason="" if found else "no_relevant_approved_chunks",
    )


class FakeCompletions:
    def __init__(self, content: str) -> None:
        self.content = content
        self.calls: list[dict] = []

    def create(self, **kwargs) -> SimpleNamespace:
        self.calls.append(kwargs)
        message = SimpleNamespace(content=self.content)
        choice = SimpleNamespace(message=message)
        return SimpleNamespace(choices=[choice])


class FakeClient:
    def __init__(self, content: str) -> None:
        self.chat = SimpleNamespace(completions=FakeCompletions(content))


class FakeRetriever:
    def __init__(self, retrieval: RetrievalResult) -> None:
        self.retrieval = retrieval
        self.calls = 0

    def retrieve(self, query: str) -> RetrievalResult:
        self.calls += 1
        return self.retrieval


def test_generation_returns_structured_citation_and_freshness() -> None:
    client = FakeClient("The expense ratio is 0.99%. The minimum SIP is 100 rupees.")
    generator = Generator(client=client, retriever=FakeRetriever(make_retrieval()))  # type: ignore[arg-type]

    result = generator.generate("What is the expense ratio of HDFC Large Cap Fund Direct Growth?")

    assert result.type == "factual"
    assert result.citation == {"title": "HDFC Test Fund", "url": APPROVED_URL}
    assert result.last_updated_from_sources == "2026-12-01"
    assert "0.99%" in result.answer
    assert client.chat.completions.calls[0]["model"] == settings.groq_model


def test_generation_strips_url_and_limits_sentences() -> None:
    content = (
        "First answer. Second answer. Third answer. Fourth answer. "
        "Source: https://example.com/fake Last updated from sources: 2020-01-01"
    )
    client = FakeClient(content)
    generator = Generator(client=client, retriever=FakeRetriever(make_retrieval()))  # type: ignore[arg-type]

    result = generator.generate("What is the expense ratio of HDFC Large Cap Fund Direct Growth?")

    assert result.answer.count(".") <= 3
    assert "https://" not in result.answer
    assert "Last updated" not in result.answer


def test_generation_not_found_fallback() -> None:
    client = FakeClient("Should not be used.")
    retriever = FakeRetriever(make_retrieval(found=False))
    generator = Generator(client=client, retriever=retriever)  # type: ignore[arg-type]

    result = generator.generate("What is the expense ratio of HDFC Large Cap Fund Direct Growth?")

    assert result.type == "not_found"
    assert "could not find" in result.answer.lower()
    assert retriever.calls == 1
    assert client.chat.completions.calls == []


def test_llm_not_found_answer_uses_fallback_citation() -> None:
    from backend.rag.prompts import FALLBACK_NOT_FOUND

    client = FakeClient(FALLBACK_NOT_FOUND)
    generator = Generator(client=client, retriever=FakeRetriever(make_retrieval()))  # type: ignore[arg-type]

    result = generator.generate("What is the phone number of the fund manager?")

    assert result.type == "not_found"
    assert result.citation["url"].endswith("hdfc-mutual-funds")


def test_advice_query_refused_without_llm_call() -> None:
    client = FakeClient("Should not be used.")
    retriever = FakeRetriever(make_retrieval())
    generator = Generator(client=client, retriever=retriever)  # type: ignore[arg-type]

    result = generator.generate("Should I buy HDFC Mid Cap Fund?")

    assert result.type == "refusal_advice"
    assert "cannot provide investment advice" in result.answer
    assert retriever.calls == 0
    assert client.chat.completions.calls == []


def test_performance_query_refused_without_llm_call() -> None:
    client = FakeClient("Should not be used.")
    generator = Generator(client=client, retriever=FakeRetriever(make_retrieval()))  # type: ignore[arg-type]

    result = generator.generate("Which fund gave better returns over 3 years?")

    assert result.type == "refusal_performance"
    assert "cannot compute, compare, or claim returns" in result.answer
    assert client.chat.completions.calls == []


def test_pii_query_refused_without_llm_call() -> None:
    client = FakeClient("Should not be used.")
    generator = Generator(client=client, retriever=FakeRetriever(make_retrieval()))  # type: ignore[arg-type]

    result = generator.generate("My Aadhaar is 123456789012, what is the expense ratio?")

    assert result.type == "refusal_pii"
    assert "personal information" in result.answer
    assert client.chat.completions.calls == []


def test_empty_query_returns_prompt_without_llm_call() -> None:
    client = FakeClient("Should not be used.")
    generator = Generator(client=client, retriever=FakeRetriever(make_retrieval()))  # type: ignore[arg-type]

    result = generator.generate("   ")

    assert result.type == "empty_query"
    assert client.chat.completions.calls == []

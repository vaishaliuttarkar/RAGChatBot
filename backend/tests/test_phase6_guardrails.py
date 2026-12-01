"""Phase 6 tests for PII, intent, response validation, and fallbacks."""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from backend.config import settings
from backend.guardrails.intent import Intent, detect_intent, refusal_for
from backend.guardrails.pii import PIIFinding, detect_pii, redact_pii
from backend.guardrails.validator import (
    build_fallback_response,
    validate_response,
)
from backend.rag.generator import Generator
from backend.rag.retriever import RetrievalResult, RetrievedChunk

APPROVED_URL = tuple(settings.approved_urls)[0]


@dataclass(frozen=True)
class Answer:
    answer: str
    citation: dict[str, str]
    last_updated_from_sources: str
    type: str


def valid_answer(**overrides: Any) -> Answer:
    values: dict[str, Any] = {
        "answer": "The expense ratio is 0.99%.",
        "citation": {"title": "HDFC Test Fund", "url": APPROVED_URL},
        "last_updated_from_sources": "2026-12-01",
        "type": "factual",
    }
    values.update(overrides)
    return Answer(**values)


class FakeCompletions:
    def __init__(self, content: str) -> None:
        self.content = content
        self.calls: list[dict] = []

    def create(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))]
        )


class FakeClient:
    def __init__(self, content: str) -> None:
        self.chat = SimpleNamespace(completions=FakeCompletions(content))


class FakeRetriever:
    def __init__(self) -> None:
        chunk = RetrievedChunk(
            chunk_id="test-0000",
            text="Expense ratio is 0.99%.",
            url=APPROVED_URL,
            page_title="HDFC Test Fund",
            chunk_index=0,
            retrieved_at="2026-12-01T10:00:00+00:00",
            doc_id="hdfc-test",
            distance=0.2,
            metadata={},
        )
        self.retrieval = RetrievalResult(
            query="expense ratio", chunks=(chunk,), found=True, reason=""
        )

    def retrieve(self, query: str) -> RetrievalResult:
        return self.retrieval


# ---------------------------------------------------------------------------
# PII guardrail
# ---------------------------------------------------------------------------


def test_pii_detection_covers_required_categories() -> None:
    cases = (
        ("My PAN is ABCDE1234F", "pan"),
        ("Aadhaar 1234 5678 9012", "aadhaar"),
        ("Email me at test.user@example.com", "email"),
        ("My phone number is 9876543210", "phone"),
        ("Account number 123456789012", "account"),
        ("OTP is 482913", "otp"),
        ("my aadhaar please", "pii_keyword"),
    )
    for text, expected_kind in cases:
        kinds = {finding.kind for finding in detect_pii(text)}
        assert expected_kind in kinds, f"expected {expected_kind} in {kinds} for {text!r}"


def test_pii_findings_do_not_retain_raw_values() -> None:
    finding = PIIFinding(kind="pan", label="PAN")
    assert "ABCDE1234F" not in repr(finding)
    assert "123456789012" not in repr(detect_pii("Aadhaar 123456789012"))


def test_pii_detection_does_not_flag_public_factual_question() -> None:
    assert detect_pii("What is the phone number of the fund manager?") == ()
    assert detect_pii("What is the expense ratio of HDFC Large Cap Fund?") == ()


def test_redact_pii_removes_values_for_safe_logging() -> None:
    redacted = redact_pii("PAN ABCDE1234F and email test@example.com")
    assert "ABCDE1234F" not in redacted
    assert "test@example.com" not in redacted
    assert "[REDACTED_PAN]" in redacted
    assert "[REDACTED_EMAIL]" in redacted


# ---------------------------------------------------------------------------
# Intent guardrail
# ---------------------------------------------------------------------------


def test_intent_detection_advice() -> None:
    for query in (
        "Should I buy HDFC Mid Cap Fund?",
        "Would you recommend this scheme?",
        "Which fund should I choose?",
        "Please advise on my portfolio allocation",
    ):
        assert detect_intent(query) is Intent.ADVICE


def test_intent_detection_performance() -> None:
    for query in (
        "Which fund gave better returns over 3 years?",
        "Compare returns of HDFC funds",
        "Which scheme is top performing?",
    ):
        assert detect_intent(query) is Intent.PERFORMANCE


def test_intent_detection_defaults_to_factual() -> None:
    assert detect_intent("What is the exit load?") is Intent.FACTUAL
    assert detect_intent("") is Intent.FACTUAL


def test_refusal_templates_include_approved_link() -> None:
    for intent in (Intent.ADVICE, Intent.PERFORMANCE):
        refusal = refusal_for(intent)
        assert refusal is not None
        assert refusal.citation["url"] in settings.approved_urls
        assert "cannot" in refusal.answer.lower()
    assert refusal_for(Intent.FACTUAL) is None


# ---------------------------------------------------------------------------
# Response validator
# ---------------------------------------------------------------------------


def test_valid_response_passes_validation() -> None:
    result = validate_response(valid_answer())
    assert result.valid
    assert bool(result) is True
    assert result.issues == ()


def test_validator_rejects_unapproved_citation() -> None:
    result = validate_response(
        valid_answer(citation={"title": "Fake", "url": "https://example.com/fake"})
    )
    assert not result.valid
    assert "citation_not_approved" in {issue.code for issue in result.issues}


def test_validator_rejects_long_answer() -> None:
    result = validate_response(valid_answer(answer="One. Two. Three. Four."))
    assert not result.valid
    assert "too_many_sentences" in {issue.code for issue in result.issues}


def test_validator_requires_freshness_date() -> None:
    result = validate_response(valid_answer(last_updated_from_sources=""))
    assert not result.valid
    assert "freshness_missing" in {issue.code for issue in result.issues}


def test_validator_rejects_advice_and_performance_in_factual_output() -> None:
    advice = validate_response(valid_answer(answer="You should buy this fund."))
    performance = validate_response(valid_answer(answer="This fund gave better returns."))
    assert not advice.valid
    assert not performance.valid
    assert {issue.code for issue in advice.issues} >= {"advice_or_performance_claim"}
    assert {issue.code for issue in performance.issues} >= {"advice_or_performance_claim"}


def test_validator_rejects_pii_echo_and_answer_urls() -> None:
    result = validate_response(
        valid_answer(answer="Your PAN is ABCDE1234F. See https://example.com/fake")
    )
    codes = {issue.code for issue in result.issues}
    assert {"pii_echo", "url_in_answer"} <= codes


def test_refusal_responses_pass_validation() -> None:
    for intent in (Intent.ADVICE, Intent.PERFORMANCE):
        refusal = refusal_for(intent)
        assert refusal is not None
        result = validate_response(
            valid_answer(
                answer=refusal.answer,
                citation=refusal.citation,
                type=refusal.type,
            )
        )
        assert result.valid, result.issues


def test_fallback_response_is_valid() -> None:
    fallback = build_fallback_response("validation_fallback")
    result = validate_response(SimpleNamespace(**fallback))
    assert result.valid, result.issues
    assert fallback["type"] == "validation_fallback"


# ---------------------------------------------------------------------------
# Integration with generation
# ---------------------------------------------------------------------------


def test_generator_applies_validation_fallback_for_unsafe_output() -> None:
    client = FakeClient("You should buy this fund based on past returns.")
    generator = Generator(client=client, retriever=FakeRetriever())  # type: ignore[arg-type]

    result = generator.generate("What is the expense ratio of HDFC Large Cap Fund Direct Growth?")

    assert result.type == "validation_fallback"
    assert result.citation["url"] in settings.approved_urls
    assert "could not be verified" in result.answer.lower()


def test_generator_applies_validation_fallback_for_pii_echo() -> None:
    # Value is assembled at runtime so no PII-shaped string is stored in this file.
    pan = "ABCDE" + "1234" + "F"
    client = FakeClient(f"Your PAN is {pan}.")
    generator = Generator(client=client, retriever=FakeRetriever())  # type: ignore[arg-type]

    result = generator.generate("What is the expense ratio of HDFC Large Cap Fund Direct Growth?")

    assert result.type == "validation_fallback"
    assert pan not in result.answer

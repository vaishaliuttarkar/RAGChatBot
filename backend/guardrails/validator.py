"""Phase 6 guardrail: final response validation.

Checks every generated answer for required format and safety rules before it
is returned: exactly one approved citation, at most three sentences, a fresh
date line, no advice/performance phrasing in factual output, and no PII echo.
Provides a standard fallback builder for validation failures.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

from backend.config import SOURCE_NAMES_BY_URL, settings
from backend.guardrails.intent import Intent, detect_intent
from backend.guardrails.pii import detect_pii
from backend.rag.prompts import FALLBACK_VALIDATION

FALLBACK_SOURCE_URL = "https://groww.in/mutual-funds/amc/hdfc-mutual-funds"
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
URL_PATTERN = re.compile(r"https?://\S+", re.IGNORECASE)


class AnswerLike(Protocol):
    """Duck-typed shape of a structured answer (avoids circular imports)."""

    answer: str
    citation: dict[str, str]
    last_updated_from_sources: str
    type: str


@dataclass(frozen=True)
class ValidationIssue:
    """A single validation failure."""

    code: str
    message: str


@dataclass(frozen=True)
class ValidationResult:
    """Outcome of validating one structured answer."""

    issues: tuple[ValidationIssue, ...]

    @property
    def valid(self) -> bool:
        return not self.issues

    def __bool__(self) -> bool:
        return self.valid


def _sentence_count(text: str) -> int:
    sentences = [part for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part.strip()]
    return len(sentences)


def _validate_citation(citation: Any) -> list[ValidationIssue]:
    if not isinstance(citation, dict):
        return [
            ValidationIssue(
                code="citation_missing",
                message="The answer must include exactly one citation object.",
            )
        ]

    issues: list[ValidationIssue] = []
    url = str(citation.get("url", "")).strip()
    title = str(citation.get("title", "")).strip()

    if not url or url not in settings.approved_urls:
        issues.append(
            ValidationIssue(
                code="citation_not_approved",
                message="The citation URL must come from the approved source allowlist.",
            )
        )
    if not title:
        issues.append(
            ValidationIssue(code="citation_title_missing", message="The citation needs a source title.")
        )
    return issues


def validate_response(
    response: AnswerLike,
    *,
    max_sentences: int | None = None,
) -> ValidationResult:
    """Validate a structured answer against format and safety rules."""
    limit = settings.max_answer_sentences if max_sentences is None else max_sentences
    issues: list[ValidationIssue] = []

    answer = str(getattr(response, "answer", "") or "").strip()
    response_type = str(getattr(response, "type", "") or "")

    if not answer:
        issues.append(ValidationIssue(code="empty_answer", message="The answer text is empty."))
    else:
        if _sentence_count(answer) > limit:
            issues.append(
                ValidationIssue(
                    code="too_many_sentences",
                    message=f"The answer must contain at most {limit} sentences.",
                )
            )
        if URL_PATTERN.search(answer):
            issues.append(
                ValidationIssue(
                    code="url_in_answer",
                    message="URLs must appear in the citation field, not in the answer text.",
                )
            )
        if detect_pii(answer):
            issues.append(
                ValidationIssue(code="pii_echo", message="The answer echoes possible personal information.")
            )
        if response_type == "factual":
            if detect_intent(answer) is not Intent.FACTUAL:
                issues.append(
                    ValidationIssue(
                        code="advice_or_performance_claim",
                        message="A factual answer must not contain advice or performance claims.",
                    )
                )

    issues.extend(_validate_citation(getattr(response, "citation", None)))

    freshness = str(getattr(response, "last_updated_from_sources", "") or "").strip()
    if not DATE_PATTERN.fullmatch(freshness):
        issues.append(
            ValidationIssue(
                code="freshness_missing",
                message="The answer needs a valid 'Last updated from sources: YYYY-MM-DD' value.",
            )
        )

    return ValidationResult(issues=tuple(issues))


def build_fallback_response(
    reason_code: str = "validation_failed",
    *,
    citation_url: str | None = None,
) -> dict[str, object]:
    """Build a safe structured response when validation fails."""
    url = citation_url or FALLBACK_SOURCE_URL
    if url not in settings.approved_urls:
        url = FALLBACK_SOURCE_URL
    return {
        "answer": FALLBACK_VALIDATION,
        "citation": {
            "title": SOURCE_NAMES_BY_URL.get(url, "HDFC Mutual Fund on Groww"),
            "url": url,
        },
        "last_updated_from_sources": date.today().isoformat(),
        "type": reason_code,
    }


__all__ = [
    "AnswerLike",
    "ValidationIssue",
    "ValidationResult",
    "build_fallback_response",
    "validate_response",
]

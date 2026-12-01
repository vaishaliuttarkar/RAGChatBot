"""RAG Stage 5: Generation.

Generate grounded, factual answers using Groq and attach one approved citation
plus a freshness line.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from groq import Groq

from backend.config import SOURCE_NAMES_BY_URL, settings
from backend.guardrails.ambiguity import needs_scheme_clarification
from backend.guardrails.injection import detect_prompt_injection
from backend.guardrails.intent import approved_link_citation, detect_intent, refusal_for
from backend.guardrails.pii import detect_pii, finding_labels, redact_pii
from backend.guardrails.validator import build_fallback_response, validate_response
from backend.rag.prompts import (
    FALLBACK_CLARIFICATION,
    FALLBACK_INJECTION,
    FALLBACK_NOT_FOUND,
    FALLBACK_PII,
    SYSTEM_PROMPT,
    build_user_prompt,
)
from backend.rag.retriever import RetrievalResult, Retriever, get_retriever

logger = logging.getLogger(__name__)

FALLBACK_SOURCE_URL = "https://groww.in/mutual-funds/amc/hdfc-mutual-funds"


@dataclass(frozen=True)
class GeneratedAnswer:
    """Structured user-facing answer."""

    answer: str
    citation: dict[str, str]
    last_updated_from_sources: str
    type: str


class GenerationError(RuntimeError):
    """Raised when Groq generation cannot be completed."""


def _today_utc() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _source_date(retrieval: RetrievalResult) -> str:
    dates = [chunk.retrieved_at[:10] for chunk in retrieval.chunks if chunk.retrieved_at]
    return max(dates) if dates else _today_utc()


def _fallback_citation() -> dict[str, str]:
    return {
        "title": SOURCE_NAMES_BY_URL.get(FALLBACK_SOURCE_URL, "HDFC Mutual Fund on Groww"),
        "url": FALLBACK_SOURCE_URL,
    }


def _clean_answer(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"Last updated from sources:.*$", "", cleaned, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    cleaned = re.sub(r"\[Source[^\]]*\]", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _limit_sentences(text: str, max_sentences: int) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    if len(sentences) <= max_sentences:
        return text.strip()

    limited = " ".join(sentences[:max_sentences]).strip()
    if not limited.endswith((".", "!", "?")):
        limited += "."
    return limited


def _extract_message_content(response: Any) -> str:
    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError, KeyError) as exc:
        raise GenerationError("Groq response did not contain message content.") from exc
    if not content or not str(content).strip():
        raise GenerationError("Groq returned an empty answer.")
    return str(content)


class Generator:
    """Generate structured answers from retrieval results."""

    def __init__(
        self,
        client: Any | None = None,
        *,
        retriever: Retriever | None = None,
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 250,
    ) -> None:
        self.retriever = retriever or get_retriever()
        self.model = model or settings.groq_model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._client = client
        if self._client is None:
            settings.validate()
            self._client = Groq(api_key=settings.groq_api_key)

    def _generate_text(self, query: str, retrieval: RetrievalResult) -> str:
        user_prompt = build_user_prompt(query, retrieval)
        response = self._client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )
        return _extract_message_content(response)

    def generate(
        self,
        query: str,
        retrieval: RetrievalResult | None = None,
    ) -> GeneratedAnswer:
        """Generate an answer for ``query``.

        Returns a structured answer with exactly one approved citation and a
        freshness line. PII, prompt-injection, advice/performance, and ambiguous
        inputs are refused or clarified before any LLM call.
        """
        normalized_query = query.strip()
        today = _today_utc()

        if not normalized_query:
            return GeneratedAnswer(
                answer="Please ask a factual question about the approved HDFC Mutual Fund sources.",
                citation=_fallback_citation(),
                last_updated_from_sources=today,
                type="empty_query",
            )

        # Guardrail 1: PII. Log categories and a redacted preview only — never raw input.
        pii_findings = detect_pii(normalized_query)
        if pii_findings:
            logger.info("PII guardrail triggered: %s", finding_labels(pii_findings))
            logger.debug("Redacted query preview: %s", redact_pii(normalized_query)[:120])
            return GeneratedAnswer(
                answer=FALLBACK_PII,
                citation=_fallback_citation(),
                last_updated_from_sources=today,
                type="refusal_pii",
            )

        # Guardrail 2: prompt injection. Never let user text override the rules.
        if detect_prompt_injection(normalized_query):
            logger.info("Prompt-injection guardrail triggered.")
            return GeneratedAnswer(
                answer=FALLBACK_INJECTION,
                citation=approved_link_citation(),
                last_updated_from_sources=today,
                type="refusal_injection",
            )

        # Guardrail 3: out-of-scope intent (advice / performance comparison).
        refusal = refusal_for(detect_intent(normalized_query))
        if refusal:
            return GeneratedAnswer(
                answer=refusal.answer,
                citation=refusal.citation,
                last_updated_from_sources=today,
                type=refusal.type,
            )

        # Guardrail 4: ambiguous scheme-specific facts need clarification.
        if needs_scheme_clarification(normalized_query):
            logger.info("Ambiguity guardrail triggered.")
            return GeneratedAnswer(
                answer=FALLBACK_CLARIFICATION,
                citation=approved_link_citation(),
                last_updated_from_sources=today,
                type="clarification_needed",
            )

        retrieval = retrieval or self.retriever.retrieve(normalized_query)
        if not retrieval.found or not retrieval.chunks:
            return GeneratedAnswer(
                answer=FALLBACK_NOT_FOUND,
                citation=_fallback_citation(),
                last_updated_from_sources=today,
                type="not_found",
            )

        try:
            raw_answer = self._generate_text(normalized_query, retrieval)
        except Exception as exc:
            logger.error("Generation failed: %s", type(exc).__name__)
            raise GenerationError("Unable to generate an answer from the configured LLM.") from exc

        answer = _clean_answer(raw_answer)
        answer = _limit_sentences(answer, settings.max_answer_sentences)

        if not answer or answer.rstrip(".").strip().lower() == FALLBACK_NOT_FOUND.rstrip(".").strip().lower():
            return GeneratedAnswer(
                answer=FALLBACK_NOT_FOUND,
                citation=_fallback_citation(),
                last_updated_from_sources=_source_date(retrieval),
                type="not_found",
            )

        source = retrieval.primary_citation
        if not source:
            source = _fallback_citation()

        candidate = GeneratedAnswer(
            answer=answer,
            citation={
                "title": str(source.get("title", "")),
                "url": str(source.get("url", "")),
            },
            last_updated_from_sources=_source_date(retrieval),
            type="factual",
        )

        # Guardrail 5: final format/safety validation before returning.
        validation = validate_response(candidate)
        if not validation.valid:
            logger.warning(
                "Response validation failed: %s",
                ", ".join(issue.code for issue in validation.issues),
            )
            return GeneratedAnswer(**build_fallback_response("validation_fallback"))

        return candidate


_default_generator: Generator | None = None


def get_generator() -> Generator:
    """Return a process-wide cached generator."""
    global _default_generator
    if _default_generator is None:
        _default_generator = Generator()
    return _default_generator


__all__ = [
    "GeneratedAnswer",
    "GenerationError",
    "Generator",
    "get_generator",
]

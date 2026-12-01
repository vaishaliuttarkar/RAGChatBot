"""Phase 6 guardrail: user-intent classification.

Detects out-of-scope requests (investment advice/portfolio guidance and
performance comparisons) before retrieval or generation, and provides polite
refusal templates that link back to an approved Groww source.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from backend.config import SOURCE_NAMES_BY_URL, settings
from backend.rag.prompts import FALLBACK_ADVICE, FALLBACK_PERFORMANCE

AMC_URL = "https://groww.in/mutual-funds/amc/hdfc-mutual-funds"


class Intent(str, Enum):
    """Supported query intents."""

    FACTUAL = "factual"
    ADVICE = "advice"
    PERFORMANCE = "performance"


@dataclass(frozen=True)
class Refusal:
    """Safe refusal response for an out-of-scope intent."""

    intent: Intent
    answer: str
    type: str
    citation: dict[str, str]


ADVICE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:should i|you should|we should|one should) (?:buy|sell|invest|choose|hold|pick)\b", re.IGNORECASE),
    re.compile(r"\bwould you (?:recommend|suggest|advise)\b", re.IGNORECASE),
    re.compile(r"\bcan you (?:recommend|suggest|advise)\b", re.IGNORECASE),
    re.compile(r"\bwhich (?:fund|scheme) should i\b", re.IGNORECASE),
    re.compile(r"\bbest fund to (?:buy|invest|pick)\b", re.IGNORECASE),
    re.compile(r"\bportfolio (?:advice|allocation|recommendation)\b", re.IGNORECASE),
    re.compile(r"\bgood investment\b", re.IGNORECASE),
    re.compile(r"\bis it (?:good|wise|better) to invest\b", re.IGNORECASE),
    re.compile(r"\bwhat should i invest in\b", re.IGNORECASE),
    re.compile(r"\bplease (?:recommend|advise)\b", re.IGNORECASE),
)

PERFORMANCE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bbetter returns?\b", re.IGNORECASE),
    re.compile(r"\bbest returns?\b", re.IGNORECASE),
    re.compile(r"\bcompare returns?\b", re.IGNORECASE),
    re.compile(r"\breturn comparison\b", re.IGNORECASE),
    re.compile(r"\btop performing\b", re.IGNORECASE),
    re.compile(r"\bhighest returns?\b", re.IGNORECASE),
    re.compile(r"\bwhich (?:fund|scheme) performed better\b", re.IGNORECASE),
    re.compile(r"\bmore returns? (?:than|compared)\b", re.IGNORECASE),
    re.compile(r"\bpast performance comparison\b", re.IGNORECASE),
)


def _matches_any(text: str, patterns: tuple[re.Pattern[str], ...]) -> bool:
    return any(pattern.search(text) for pattern in patterns)


def detect_intent(query: str) -> Intent:
    """Classify a query into factual, advice, or performance intent.

    Advice takes precedence when a query contains both out-of-scope signals.
    """
    if not query or not query.strip():
        return Intent.FACTUAL

    normalized = query.strip()
    if _matches_any(normalized, ADVICE_PATTERNS):
        return Intent.ADVICE
    if _matches_any(normalized, PERFORMANCE_PATTERNS):
        return Intent.PERFORMANCE
    return Intent.FACTUAL


def approved_link_citation() -> dict[str, str]:
    """Return the approved AMC link used in refusal responses."""
    url = AMC_URL if AMC_URL in settings.approved_urls else next(iter(sorted(settings.approved_urls)))
    return {"title": SOURCE_NAMES_BY_URL.get(url, "HDFC Mutual Fund on Groww"), "url": url}


def refusal_for(intent: Intent, *, citation: dict[str, str] | None = None) -> Refusal | None:
    """Build a polite refusal for out-of-scope intents."""
    if intent is Intent.ADVICE:
        return Refusal(
            intent=intent,
            answer=FALLBACK_ADVICE,
            type="refusal_advice",
            citation=citation or approved_link_citation(),
        )
    if intent is Intent.PERFORMANCE:
        return Refusal(
            intent=intent,
            answer=FALLBACK_PERFORMANCE,
            type="refusal_performance",
            citation=citation or approved_link_citation(),
        )
    return None


__all__ = [
    "ADVICE_PATTERNS",
    "PERFORMANCE_PATTERNS",
    "Intent",
    "Refusal",
    "approved_link_citation",
    "detect_intent",
    "refusal_for",
]

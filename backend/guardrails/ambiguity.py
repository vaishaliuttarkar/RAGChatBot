"""Phase 9 hardening: ambiguity detection for scheme-specific facts.

A question such as "What is the expense ratio?" has several possible answers in
the approved corpus. Asking for clarification is safer than returning an
arbitrary scheme's value with a citation.
"""

from __future__ import annotations

import re

SCHEME_MARKERS: tuple[str, ...] = (
    "large cap",
    "mid cap",
    "elss",
    "tax saver",
    "flexi cap",
    "hdfc equity fund",
    "amc",
    "fund house",
    "hdfc mutual fund",
)

ATTRIBUTE_PATTERN = re.compile(
    r"\b(?:expense ratio|exit load|minimum\s+sip|min\.?\s*sip|"
    r"lock[ -]?in|riskometer|benchmark|nav|aum)\b",
    re.IGNORECASE,
)


def needs_scheme_clarification(text: str) -> bool:
    """Return True for a scheme-specific attribute query without a scheme name."""
    if not text or not text.strip() or not ATTRIBUTE_PATTERN.search(text):
        return False

    normalized = text.lower()
    return not any(marker in normalized for marker in SCHEME_MARKERS)


__all__ = ["ATTRIBUTE_PATTERN", "SCHEME_MARKERS", "needs_scheme_clarification"]

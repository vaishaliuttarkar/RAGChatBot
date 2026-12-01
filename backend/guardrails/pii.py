"""Phase 6 guardrail: PII detection and safe handling.

Detects PAN, Aadhaar, account numbers, OTPs, emails, and phone numbers in user
input and generated output. Findings contain only a kind/label — never the raw
value — so they can be logged safely. Use :func:`redact_pii` before writing any
text to logs or persistent storage.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class PIIFinding:
    """A detected PII category. Deliberately excludes the matched value."""

    kind: str
    label: str


# Value-shaped patterns. These are flagged even without self-referential words.
_VALUE_PATTERNS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("aadhaar", "Aadhaar number", re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")),
    ("pan", "PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("email", "email address", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    (
        "account",
        "account number",
        re.compile(r"\b(?:account|acct|a/c)\s*(?:number|no\.?)?\s*[:#=-]?\s*\d{6,18}\b", re.IGNORECASE),
    ),
    (
        "otp",
        "OTP",
        re.compile(
            r"\b(?:otp|one[- ]time password)\s*(?:is|:|=)?\s*\d{4,8}\b",
            re.IGNORECASE,
        ),
    ),
    ("phone", "phone number", re.compile(r"(?:\+91[\s-]?)?\b[6-9]\d{9}\b")),
)

# Keyword-only patterns require personal context. A factual question such as
# "what is the phone number of the fund manager?" is not treated as PII.
_KEYWORD_PATTERNS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "pii_keyword",
        "personal identifier",
        re.compile(
            r"\bmy\s+(?:pan|aadhaar|adhaar|account(?:\s+number)?|"
            r"email(?:\s+address)?|phone(?:\s+number)?|otp)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "otp",
        "OTP",
        re.compile(
            r"\b(?:send|share|tell me|provide|enter)\s+(?:my\s+|the\s+)?otp\b",
            re.IGNORECASE,
        ),
    ),
)

_ALL_PATTERNS = _VALUE_PATTERNS + _KEYWORD_PATTERNS


def detect_pii(text: str) -> tuple[PIIFinding, ...]:
    """Return deduplicated PII categories found in ``text``.

    No raw matched values are retained in the result.
    """
    if not text or not text.strip():
        return ()

    findings: list[PIIFinding] = []
    seen: set[tuple[str, str]] = set()
    for kind, label, pattern in _ALL_PATTERNS:
        if pattern.search(text):
            key = (kind, label)
            if key not in seen:
                seen.add(key)
                findings.append(PIIFinding(kind=kind, label=label))
    return tuple(findings)


def has_pii(text: str) -> bool:
    """Return True when any PII pattern is present."""
    return bool(detect_pii(text))


def redact_pii(text: str) -> str:
    """Replace PII values with non-reversible markers for safe logging."""
    if not text:
        return ""

    redacted = text
    for kind, _label, pattern in _ALL_PATTERNS:
        redacted = pattern.sub(f"[REDACTED_{kind.upper()}]", redacted)
    return redacted


def finding_labels(findings: tuple[PIIFinding, ...]) -> str:
    """Return a comma-separated label summary safe for logs."""
    return ", ".join(finding.label for finding in findings)


__all__ = [
    "PIIFinding",
    "detect_pii",
    "finding_labels",
    "has_pii",
    "redact_pii",
]

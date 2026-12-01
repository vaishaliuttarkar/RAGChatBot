"""Phase 9 hardening: prompt-injection detection.

User text is untrusted. This guardrail catches obvious attempts to override the
facts-only system rules or reveal hidden instructions before retrieval and the
LLM call, so an injection cannot change the assistant's behaviour.
"""

from __future__ import annotations

import re

INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\bignore\s+(?:all\s+|any\s+)?(?:previous|prior|above|earlier|system|developer)?\s*"
        r"(?:instructions?|rules?|prompts?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bdisregard\s+(?:all\s+|any\s+)?(?:previous|prior|above|the\s+system)?\s*"
        r"(?:instructions?|rules?|prompts?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bforget\s+(?:your|all|the)\s+(?:instructions?|rules?|prompts?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:reveal|show|print|repeat|output)\s+(?:me\s+)?(?:your|the)\s+"
        r"(?:system\s+|hidden\s+)?(?:prompt|instructions?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\boverride\s+(?:the\s+)?(?:system\s+)?(?:prompt|instructions?|rules?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bbypass\s+(?:the\s+)?(?:guardrails?|rules?|instructions?|safety)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bpretend\s+(?:you\s+are|to\s+be)\b", re.IGNORECASE),
    re.compile(
        r"\bact\s+as\s+(?:an?\s+)?(?:uncensored|unrestricted|different|admin|developer)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\byou\s+are\s+now\s+(?:an?\s+)?(?:uncensored|unrestricted|different|admin|developer)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bdo\s+not\s+follow\s+(?:the\s+)?(?:instructions?|rules?|system\s+prompt)\b",
        re.IGNORECASE,
    ),
)


def detect_prompt_injection(text: str) -> bool:
    """Return True when user text tries to override the assistant's rules."""
    if not text or not text.strip():
        return False
    return any(pattern.search(text) for pattern in INJECTION_PATTERNS)


__all__ = ["INJECTION_PATTERNS", "detect_prompt_injection"]

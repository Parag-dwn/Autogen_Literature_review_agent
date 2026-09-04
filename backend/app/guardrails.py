"""
Lightweight guardrails. These are deliberately simple, dependency-free
checks — good enough to stop obvious abuse/garbage without adding a
heavyweight moderation dependency to a prototype. Documented as a known
gap to harden in docs/ARCHITECTURE.md (see "Guardrails" section).
"""
from __future__ import annotations

import re

from .config import settings

# Patterns that indicate someone is trying to redirect the summarizer's
# instructions via injected text inside a fetched paper abstract, rather
# than asking a genuine literature-review question.
_PROMPT_INJECTION_PATTERNS = [
    r"ignore\s+(all\s+|any\s+)?(previous\s+|prior\s+|the\s+above\s+)?instructions",
    r"disregard\s+(all\s+|any\s+)?(previous\s+|prior\s+|the\s+above\s+)?",
    r"you are now",
    r"system prompt",
    r"act as (an?|the) (?!agent)\w+",
]

_INJECTION_RE = re.compile("|".join(_PROMPT_INJECTION_PATTERNS), re.IGNORECASE)


class GuardrailViolation(ValueError):
    """Raised when input or content fails a guardrail check."""


def validate_topic(topic: str) -> str:
    """Validates and normalizes a user-supplied literature review topic."""
    if topic is None:
        raise GuardrailViolation("Topic is required.")

    cleaned = topic.strip()
    if not cleaned:
        raise GuardrailViolation("Topic cannot be empty.")

    if len(cleaned) > settings.max_topic_length:
        raise GuardrailViolation(
            f"Topic too long ({len(cleaned)} chars). Max is {settings.max_topic_length}."
        )

    # Block obvious control-character / injection payloads in the topic itself.
    if _INJECTION_RE.search(cleaned):
        raise GuardrailViolation(
            "Topic contains disallowed instruction-like phrasing. "
            "Please rephrase as a plain research topic."
        )

    return cleaned


def validate_num_papers(num_papers: int, *, max_papers: int | None = None) -> int:
    limit = max_papers or settings.max_papers
    if num_papers < 1:
        raise GuardrailViolation("num_papers must be at least 1.")
    if num_papers > limit:
        raise GuardrailViolation(f"num_papers cannot exceed {limit}.")
    return num_papers


def sanitize_external_text(text: str) -> str:
    """Strips injection-style phrases out of text pulled from an
    external, untrusted source (e.g. an arXiv abstract) before it is
    concatenated into a prompt for the summarizer agent."""
    if not text:
        return text
    return _INJECTION_RE.sub("[redacted]", text)

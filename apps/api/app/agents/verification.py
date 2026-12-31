"""Deterministic citation verification against retrieved evidence."""

from __future__ import annotations

import re
from typing import Any

_NON_WORD = re.compile(r"[^a-z0-9 ]+")
_SPACES = re.compile(r"\s+")
_DIGITS = re.compile(r"\d+")


def citation_source_index(value: object) -> int | None:
    """Parse a citation source reference such as 1, \"S1\", \"[S2]\" or \"Source 3\"."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    match = _DIGITS.search(str(value))
    return int(match.group()) if match else None


def normalise(text: str) -> str:
    lowered = _NON_WORD.sub(" ", text.lower())
    return _SPACES.sub(" ", lowered).strip()


def quote_supported(quote: str, source_text: str) -> bool:
    """True when the quote is present verbatim or ~90% of its tokens are."""
    normalised_quote = normalise(quote)
    normalised_source = normalise(source_text)
    if not normalised_quote or not normalised_source:
        return False
    if normalised_quote in normalised_source:
        return True
    quote_tokens = normalised_quote.split()
    if len(quote_tokens) < 4:
        return False
    source_tokens = set(normalised_source.split())
    covered = sum(1 for token in quote_tokens if token in source_tokens)
    return covered / len(quote_tokens) >= 0.9


def verify_citations(
    citations: list[dict[str, Any]], evidence: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], float]:
    """Attach verification flags and return (citations, grounding score)."""
    by_chunk = {str(item["chunk_id"]): item for item in evidence}
    verified: list[dict[str, Any]] = []
    for citation in citations:
        source = by_chunk.get(str(citation.get("chunk_id")))
        supported = source is not None and quote_supported(
            str(citation.get("quote", "")), str(source.get("text", ""))
        )
        verified.append({**citation, "verified": supported})
    if not verified:
        return [], 0.0
    score = sum(1.0 for item in verified if item["verified"]) / len(verified)
    return verified, score

"""Citation verification unit tests."""

from __future__ import annotations

import uuid

from app.agents.graph import _map_answer
from app.agents.verification import (
    citation_source_index,
    normalise,
    quote_supported,
    verify_citations,
)


def test_exact_quote_is_supported() -> None:
    source = "Revenue increased by 10% to 4.2 crore rupees in FY25."

    assert quote_supported("Revenue increased by 10%", source)


def test_near_quote_passes_token_coverage() -> None:
    source = "Trade payables decreased by three percent during the year."

    assert quote_supported("trade payables decreased by three percent", source)


def test_fabricated_quote_is_rejected() -> None:
    source = "Revenue increased by 10% to 4.2 crore rupees."

    assert not quote_supported("The company acquired a competitor in Dubai", source)


def test_normalisation_strips_punctuation() -> None:
    assert normalise("  Hello,   WORLD!  ") == "hello world"


def test_verify_citations_scores_mix() -> None:
    chunk_id = uuid.uuid4()
    evidence = [
        {
            "chunk_id": str(chunk_id),
            "document_id": str(uuid.uuid4()),
            "document_title": "Financials",
            "page_start": 1,
            "text": "Revenue increased to 42 crore rupees.",
        }
    ]
    citations = [
        {"chunk_id": str(chunk_id), "quote": "Revenue increased to 42 crore rupees."},
        {"chunk_id": str(chunk_id), "quote": "Absolutely invented sentence here."},
        {"chunk_id": str(uuid.uuid4()), "quote": "Department of made up facts"},
    ]

    verified, score = verify_citations(citations, evidence)

    assert [item["verified"] for item in verified] == [True, False, False]
    assert abs(score - 1 / 3) < 1e-9


def test_citation_source_index_accepts_prefixed_values() -> None:
    assert citation_source_index(2) == 2
    assert citation_source_index("S1") == 1
    assert citation_source_index("[S2]") == 2
    assert citation_source_index("Source 3") == 3
    assert citation_source_index(None) is None
    assert citation_source_index("none") is None


def test_map_answer_resolves_s_prefixed_sources() -> None:
    evidence = [
        {
            "chunk_id": "chunk-1",
            "document_id": "doc-1",
            "document_title": "EEG paper",
            "page_start": 2,
            "text": "Raw EEG data is processed in four steps.",
        }
    ]
    result = {
        "answer": "Raw EEG data is processed in four steps.",
        "citations": [{"source": "S1", "quote": "Raw EEG data is processed in four steps."}],
        "insufficient_evidence": False,
        "mode": "llm",
    }

    mapped = _map_answer(result, evidence)

    assert len(mapped["citations"]) == 1
    assert mapped["citations"][0]["page_no"] == 2
    assert mapped["citations"][0]["chunk_id"] == "chunk-1"
    assert mapped["insufficient_evidence"] is False

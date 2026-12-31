"""Unit tests for schema validation, context building and tabular export."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from app.core.errors import AppError
from app.services.intelligence import (
    _comparison_prompt,
    _verify_comparison,
    build_context,
    extraction_table,
    validate_extraction_schema,
)

GOOD_SCHEMA = {
    "type": "object",
    "properties": {
        "vendor": {"type": "string"},
        "total": {"type": "number"},
    },
    "required": ["vendor", "total"],
}


def test_good_schema_is_accepted() -> None:
    validate_extraction_schema(GOOD_SCHEMA)


@pytest.mark.parametrize(
    "schema",
    [
        {"type": "array"},
        {"type": "object"},
        {"type": "object", "properties": {}},
        {"type": "object", "properties": {"bad name!": {"type": "string"}}},
        {"type": "object", "properties": {"x": {"type": "date"}}},
    ],
)
def test_bad_schemas_are_rejected(schema: dict[str, object]) -> None:
    with pytest.raises(AppError) as excinfo:
        validate_extraction_schema(schema)
    assert excinfo.value.status_code == 422


def test_build_context_truncates_at_budget() -> None:
    chunks = [
        SimpleNamespace(page_start=1, text="A" * 100),
        SimpleNamespace(page_start=2, text="B" * 100),
    ]

    context, truncated = build_context(chunks, 150)  # type: ignore[arg-type]

    assert truncated is True
    assert "[p.1]" in context
    assert len(context) <= 160


def test_extraction_table_flattens_documents() -> None:
    result = {
        "documents": [
            {
                "document_title": "A",
                "data": {"vendor": "Acme", "total": 100},
                "error": None,
            },
            {
                "document_title": "B",
                "data": {"vendor": "Beta"},
                "error": "No extracted text",
            },
        ]
    }

    headers, rows = extraction_table(result)

    assert headers == ["document_title", "total", "vendor", "error"]
    assert rows[0] == ["A", "100", "Acme", ""]
    assert rows[1] == ["B", "", "Beta", "No extracted text"]


def test_extraction_table_handles_missing_result() -> None:
    headers, rows = extraction_table(None)

    assert headers == ["document_title"]
    assert rows == []


def test_comparison_prompt_asks_to_search_full_text_for_risks() -> None:
    documents = [
        SimpleNamespace(
            document=SimpleNamespace(title="Financials 2025"),
            context="[p.1] No long-term borrowings are outstanding.",
        )
    ]

    prompt = _comparison_prompt(documents, ["Revenue", "Risks"])  # type: ignore[arg-type]

    assert "FULL text" in prompt
    assert "statutory dues" in prompt
    assert "Never invent a quote" in prompt


def test_verify_comparison_distinguishes_not_mentioned_from_unverified() -> None:
    prepared = SimpleNamespace(
        document=SimpleNamespace(id="doc-1", title="Financials 2025"),
        chunks=[SimpleNamespace(page_start=1, text="No long-term borrowings are outstanding.")],
    )
    result: dict[str, object] = {
        "summary": "Comparison summary",
        "rows": [
            {
                "aspect": "Risks",
                "values": [
                    {"source": 1, "value": "Not mentioned", "quote": ""},
                    {
                        "source": 1,
                        "value": "No borrowings",
                        "quote": "No long-term borrowings are outstanding.",
                    },
                    {"source": 1, "value": "Invented risk", "quote": "This quote is fabricated"},
                ],
            }
        ],
    }

    out = _verify_comparison(result, [prepared])  # type: ignore[arg-type]

    rows = out["rows"]
    assert isinstance(rows, list) and rows
    values = rows[0]["values"]
    assert values[0]["value"] == "Not mentioned"
    assert values[0]["quote"] == ""
    assert values[0]["verified"] is False
    assert values[0]["page"] is None
    assert values[1]["verified"] is True
    assert values[1]["page"] == 1
    assert values[2]["verified"] is False
    assert values[2]["quote"] == "This quote is fabricated"

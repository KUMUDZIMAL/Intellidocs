"""ReportLab rendering unit tests."""

from __future__ import annotations

import fitz
from app.services.reports import (
    ReportDocument,
    Section,
    TableData,
    _clean,
    _comparison_deltas,
    _extract_metrics,
    render_report_pdf,
)


def _sample_document() -> ReportDocument:
    return ReportDocument(
        title="Answer — Revenue ₹ report",
        subtitle="Citation-grounded answer from IntelliDocs",
        org_name="Acme Advisory",
        meta=[("Verification", "Verified against sources"), ("Grounding score", "100%")],
        sections=[
            Section("Summary", body="Revenue grew by ten percent — to 42 crore."),
            Section(
                "Sources", bullets=["Financials 2025 — page 1 (verified): “Revenue increased”"]
            ),
            Section(
                "Comparison",
                table=TableData(
                    headers=["Aspect", "Document 1", "Document 2"],
                    rows=[
                        ["Revenue", "42 crore\n“Revenue increased”\n[verified · p.1]", "45 crore"]
                    ],
                ),
            ),
        ],
    )


def test_render_report_produces_pdf_bytes() -> None:
    pdf = render_report_pdf(_sample_document())

    assert pdf[:5] == b"%PDF-"
    assert len(pdf) > 1500


def test_render_report_handles_unicode_gracefully() -> None:
    document = _sample_document()
    document.sections.append(Section("Notes", body="Devanagari: नमस्ते and symbol ₹ / €"))

    pdf = render_report_pdf(document)

    assert pdf[:5] == b"%PDF-"


def test_clean_maps_typographic_punctuation_instead_of_question_marks() -> None:
    source = "\u201cRevenue\u201d \u2014 10\u201315 \u2026 \u2018ok\u2019"
    assert _clean(source) == "&quot;Revenue&quot; - 10-15 ... &#x27;ok&#x27;"
    assert "?" not in _clean("\u201cEBITDA: Rs. 96 lakh.\u201d")


def test_render_report_appends_disclaimer_and_branding() -> None:
    pdf = render_report_pdf(_sample_document())

    with fitz.open(stream=pdf, filetype="pdf") as document:
        text = "\n".join(page.get_text() for page in document)

    assert "INTELLIDOCS" in text
    assert "Disclaimer and Limitations" in text
    assert "AI-assisted draft" in text
    assert "Confidential" in text
    assert "?" not in text


def test_extract_metrics_parses_labelled_values_and_skips_comparatives() -> None:
    profit = _extract_metrics("EBITDA Rs. 96 lakh, PAT Rs. 48 lakh", "Profitability")
    assert [(item["metric"], item["display"]) for item in profit] == [
        ("EBITDA", "Rs. 96 lakh"),
        ("PAT", "Rs. 48 lakh"),
    ]

    pat_only = _extract_metrics("PAT Rs. 62 lakh (previous year Rs. 48 lakh)", "Profitability")
    assert [(item["metric"], item["display"]) for item in pat_only] == [("PAT", "Rs. 62 lakh")]

    revenue = _extract_metrics("Rs. 3.80 crore", "Revenue")
    assert [(item["metric"], item["display"]) for item in revenue] == [
        ("Revenue", "Rs. 3.80 crore")
    ]


def test_comparison_deltas_matches_metrics_across_documents() -> None:
    rows = [
        {
            "aspect": "Revenue",
            "values": [
                {"document_id": "d1", "value": "Rs. 3.80 crore"},
                {"document_id": "d2", "value": "Rs. 4.20 crore"},
            ],
        },
        {
            "aspect": "Profitability",
            "values": [
                {"document_id": "d2", "value": "PAT Rs. 62 lakh, EBITDA Rs. 1.12 crore"},
                {"document_id": "d1", "value": "EBITDA Rs. 96 lakh, PAT Rs. 48 lakh"},
            ],
        },
        {
            "aspect": "Risks",
            "values": [
                {"document_id": "d1", "value": "Nil long-term borrowings"},
                {"document_id": "d2", "value": "No long-term borrowings"},
            ],
        },
    ]

    deltas = _comparison_deltas(rows, ["d1", "d2"])

    assert [
        (
            entry["metric"],
            entry["first"],
            entry["second"],
            entry["change"],
            entry["change_pct"],
        )
        for entry in deltas
    ] == [
        ("Revenue", "Rs. 3.80 crore", "Rs. 4.20 crore", "+0.40 crore", "+10.5%"),
        ("EBITDA", "Rs. 96 lakh", "Rs. 1.12 crore", "+16 lakh", "+16.7%"),
        ("PAT", "Rs. 48 lakh", "Rs. 62 lakh", "+14 lakh", "+29.2%"),
    ]

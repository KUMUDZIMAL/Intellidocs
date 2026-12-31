"""Spreadsheet export sanitisation tests."""

from __future__ import annotations

from app.services.intelligence import extraction_table, sanitize_export_cell


def test_formula_prefixes_are_neutralised() -> None:
    assert sanitize_export_cell("=SUM(A1:A2)") == "'=SUM(A1:A2)"
    assert sanitize_export_cell("+cmd|' /C calc'!A0") == "'+cmd|' /C calc'!A0"
    assert sanitize_export_cell("-2+3") == "'-2+3"
    assert sanitize_export_cell("@SUM(1,1)") == "'@SUM(1,1)"


def test_plain_values_are_unchanged() -> None:
    assert sanitize_export_cell("Acme Advisory") == "Acme Advisory"
    assert sanitize_export_cell("") == ""


def test_extraction_table_sanitises_cells() -> None:
    result = {
        "documents": [
            {
                "document_title": '=HYPERLINK("http://evil")',
                "data": {"vendor": "=cmd|' /C calc'!A0", "total": 100},
                "error": None,
            }
        ]
    }

    _, rows = extraction_table(result)

    assert rows[0][0].startswith("'=")
    assert any(cell.startswith("'=cmd") for cell in rows[0])

"""Unit tests for normalisation, OCR detection and chunking."""

from __future__ import annotations

from app.services.parsing import (
    ParsedPage,
    chunk_pages,
    estimate_tokens,
    needs_ocr,
    normalise_text,
)


def _page(number: int, text: str) -> ParsedPage:
    return ParsedPage(
        page_no=number,
        text=text,
        char_count=len(text),
        ocr_confidence=None,
        width=612,
        height=792,
        ocr_used=False,
    )


def test_dehyphenates_line_breaks_and_collapses_blanks() -> None:
    text = "docu-\nment  \n\n\n\nnext"

    result = normalise_text(text)

    assert "document" in result
    assert "\n\n\n" not in result
    assert "  \n" not in result


def test_needs_ocr_threshold() -> None:
    assert needs_ocr("too short", 40) is True
    assert needs_ocr("x" * 60, 40) is False


def test_estimate_tokens_is_never_zero() -> None:
    assert estimate_tokens("") == 1
    assert estimate_tokens("x" * 40) == 10


def test_chunks_keep_page_ranges_and_order() -> None:
    pages = [
        _page(1, "First paragraph about revenue. " * 12),
        _page(2, "Second page about liabilities. " * 12),
        _page(3, "Third page about cash flow. " * 12),
    ]

    chunks = chunk_pages(pages, chunk_size=60, overlap=10)

    assert len(chunks) >= 2
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    for chunk in chunks:
        assert chunk.text.strip()
        assert chunk.token_count > 0
        assert 1 <= chunk.page_start <= chunk.page_end <= 3
        assert len(chunk.chunk_hash) == 64


def test_long_paragraph_is_split_into_windows() -> None:
    pages = [_page(1, "word " * 500)]

    chunks = chunk_pages(pages, chunk_size=50, overlap=0)

    assert len(chunks) > 1
    assert all(estimate_tokens(chunk.text) <= 60 for chunk in chunks)


def test_headings_populate_section() -> None:
    pages = [
        _page(
            1,
            "1. Financial Statements\n\nRevenue increased by ten percent this year "
            "across all operating segments and regions.",
        )
    ]

    chunks = chunk_pages(pages, chunk_size=200, overlap=0)

    assert chunks
    assert chunks[0].section == "1. Financial Statements"

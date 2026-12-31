"""PDF text extraction, OCR fallback, normalisation and chunking.

Pure functions so the Celery worker can run them in a thread without a database
session. No I/O beyond the local PDF path and the Tesseract binary.
"""

from __future__ import annotations

import hashlib
import io
import math
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import fitz
import pytesseract
import structlog
from PIL import Image

from app.core.config import Settings

logger = structlog.get_logger(__name__)

_HEADING_NUMBER = re.compile(r"^\d+(?:\.\d+)*[.)]?\s+\S")
_DEHYPHENATE = re.compile(r"(\w)-\n(\w)")
_MULTI_BLANK = re.compile(r"\n{3,}")
_TRAILING_SPACE = re.compile(r"[ \t]+\n")


class ParseError(RuntimeError):
    """Raised when a PDF cannot be opened or contains no usable text."""


@dataclass(slots=True)
class ParsedPage:
    page_no: int
    text: str
    char_count: int
    ocr_confidence: float | None
    width: int
    height: int
    ocr_used: bool


@dataclass(slots=True)
class ChunkDraft:
    chunk_index: int
    text: str
    token_count: int
    page_start: int
    page_end: int
    section: str | None
    chunk_hash: str


def estimate_tokens(text: str) -> int:
    """Cheap token estimate: ~4 characters per token, never zero for text."""
    return max(1, math.ceil(len(text) / 4))


def tesseract_available() -> bool:
    return shutil.which("tesseract") is not None


def needs_ocr(text: str, minimum_chars: int) -> bool:
    return len(text.strip()) < minimum_chars


def _ocr_page(page: fitz.Page, settings: Settings) -> tuple[str, float | None, bool]:
    """Render a page and OCR it. Returns (text, confidence 0..1, attempted)."""
    try:
        pixmap = page.get_pixmap(dpi=settings.ocr_dpi)
        image = Image.open(io.BytesIO(pixmap.tobytes("png")))
    except Exception:
        logger.warning("ocr_render_failed", page=page.number + 1)
        return "", None, True

    try:
        data = pytesseract.image_to_data(
            image,
            lang=settings.ocr_language,
            output_type=pytesseract.Output.DICT,
        )
    except pytesseract.TesseractNotFoundError:
        logger.warning("tesseract_missing")
        return "", None, True
    except Exception:
        logger.warning("ocr_failed", page=page.number + 1)
        return "", None, True

    lines: dict[tuple[int, int, int], list[str]] = {}
    confidences: list[float] = []
    for index, raw in enumerate(data.get("text", [])):
        word = str(raw).strip()
        if not word:
            continue
        key = (
            int(data["block_num"][index]),
            int(data["par_num"][index]),
            int(data["line_num"][index]),
        )
        lines.setdefault(key, []).append(word)
        try:
            score = float(data["conf"][index])
        except (TypeError, ValueError, IndexError):
            continue
        if score >= 0:
            confidences.append(score)

    text = "\n".join(" ".join(words) for _, words in sorted(lines.items()))
    confidence = round(sum(confidences) / len(confidences) / 100, 4) if confidences else None
    return text, confidence, True


def extract_pages(path: Path, settings: Settings) -> list[ParsedPage]:
    try:
        document = fitz.open(path)
    except Exception as exc:
        raise ParseError(f"Could not open PDF: {exc}") from exc

    try:
        if document.needs_pass:
            raise ParseError("Encrypted PDFs are not supported")
        pages: list[ParsedPage] = []
        for index, page in enumerate(document):
            text = page.get_text("text") or ""
            ocr_used = False
            confidence: float | None = None
            if settings.ocr_enabled and needs_ocr(text, settings.ocr_min_chars_per_page):
                ocr_text, confidence, ocr_used = _ocr_page(page, settings)
                if ocr_text.strip():
                    text = ocr_text
            rect = page.rect
            pages.append(
                ParsedPage(
                    page_no=index + 1,
                    text=text,
                    char_count=len(text),
                    ocr_confidence=confidence,
                    width=int(rect.width),
                    height=int(rect.height),
                    ocr_used=ocr_used,
                )
            )
        if not pages:
            raise ParseError("PDF has no pages")
        return pages
    finally:
        document.close()


def normalise_text(text: str) -> str:
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = _DEHYPHENATE.sub(r"\1\2", cleaned)
    cleaned = _TRAILING_SPACE.sub("\n", cleaned)
    return _MULTI_BLANK.sub("\n\n", cleaned).strip()


def strip_repeated_margins(pages: list[ParsedPage]) -> None:
    """Drop lines that repeat at the top/bottom of most pages (headers/footers)."""
    if len(pages) < 3:
        return
    counts: dict[str, int] = {}
    for page in pages:
        lines = [line.strip() for line in page.text.splitlines() if line.strip()]
        for line in {*lines[:2], *lines[-2:]}:
            if 0 < len(line) <= 120:
                counts[line] = counts.get(line, 0) + 1
    threshold = max(3, math.ceil(len(pages) * 0.6))
    repeated = {line for line, count in counts.items() if count >= threshold}
    if not repeated:
        return
    for page in pages:
        lines = page.text.splitlines()
        keep: list[str] = []
        for position, line in enumerate(lines):
            edge = position < 3 or position >= len(lines) - 3
            if edge and line.strip() in repeated:
                continue
            keep.append(line)
        page.text = "\n".join(keep)
        page.char_count = len(page.text)


def _is_heading(line: str) -> bool:
    stripped = line.strip()
    if not stripped or len(stripped) > 80:
        return False
    if stripped.endswith((".", ";", ",")):
        return False
    if _HEADING_NUMBER.match(stripped):
        return True
    if stripped.isupper() and any(character.isalpha() for character in stripped):
        return True
    return stripped.istitle() and len(stripped.split()) <= 8


def _paragraphs(text: str) -> list[str]:
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    if paragraphs:
        return paragraphs
    return [line.strip() for line in text.splitlines() if line.strip()]


def _split_long(text: str, chunk_size: int, overlap: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    # Tokens are ~4 chars / ~1.33 words; keep windows inside the token budget.
    window_words = max(1, int(chunk_size * 0.75))
    overlap_words = max(0, int(overlap * 0.75))
    step = max(1, window_words - overlap_words)
    windows: list[str] = []
    for start in range(0, len(words), step):
        window = words[start : start + window_words]
        if not window:
            break
        windows.append(" ".join(window))
        if start + window_words >= len(words):
            break
    return windows


def chunk_pages(pages: list[ParsedPage], *, chunk_size: int, overlap: int) -> list[ChunkDraft]:
    drafts: list[ChunkDraft] = []
    current: list[tuple[int, str]] = []
    current_section: str | None = None
    section_cursor: str | None = None
    pending_section: str | None = None
    tokens = 0

    def flush() -> None:
        nonlocal current, tokens, current_section
        if not current:
            return
        text = "\n\n".join(piece for _, piece in current).strip()
        if not text:
            current, tokens = [], 0
            return
        page_numbers = [page for page, _ in current]
        drafts.append(
            ChunkDraft(
                chunk_index=len(drafts),
                text=text,
                token_count=estimate_tokens(text),
                page_start=min(page_numbers),
                page_end=max(page_numbers),
                section=current_section,
                chunk_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            )
        )
        seed = text[-overlap * 4 :].strip() if overlap > 0 else ""
        if seed:
            current = [(page_numbers[-1], seed)]
            tokens = estimate_tokens(seed)
            current_section = drafts[-1].section
        else:
            current = []
            tokens = 0
            current_section = None

    for page in pages:
        for paragraph in _paragraphs(page.text):
            for line in paragraph.splitlines():
                if _is_heading(line):
                    pending_section = line.strip()
            pieces = (
                _split_long(paragraph, chunk_size, overlap)
                if estimate_tokens(paragraph) > chunk_size
                else [paragraph]
            )
            for piece in pieces:
                piece_tokens = estimate_tokens(piece)
                if current and tokens + piece_tokens > chunk_size:
                    flush()
                if not current:
                    current_section = pending_section or section_cursor
                current.append((page.page_no, piece))
                tokens += piece_tokens
                if pending_section:
                    section_cursor = pending_section
                    pending_section = None

    flush()
    return drafts


def parse_document(path: Path, settings: Settings) -> tuple[list[ParsedPage], list[ChunkDraft]]:
    pages = extract_pages(path, settings)
    for page in pages:
        page.text = normalise_text(page.text)
        page.char_count = len(page.text)
    strip_repeated_margins(pages)
    if not any(page.text.strip() for page in pages):
        raise ParseError("No extractable text (OCR unavailable or empty document)")
    chunks = chunk_pages(pages, chunk_size=settings.chunk_size, overlap=settings.chunk_overlap)
    return pages, chunks

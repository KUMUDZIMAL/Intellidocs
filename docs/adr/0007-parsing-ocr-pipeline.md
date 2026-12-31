# ADR 0007 — Parsing, OCR and chunking pipeline

## Status
Accepted (Phase 6)

## Context
Uploads land in object storage as opaque bytes. Retrieval needs clean page text
with page numbers, and the pipeline must survive re-runs, bad files, and brokers
that are briefly unavailable.

## Decision

1. **Asynchronous parsing.** `POST /documents/{id}/commit` publishes
   `ingest.document` to the `ingest` queue via a lightweight Celery client. The
   upload is committed even if the broker is down; a reprocess endpoint requeues.
2. **Two-plane execution.** The API enqueues; the worker (which carries
   `tesseract-ocr`) downloads the object, parses it, and writes pages/chunks.
   Parsing is CPU-bound and runs in `asyncio.to_thread`.
3. **Extraction.** PyMuPDF `get_text("text")` per page. If a page has fewer than
   `OCR_MIN_CHARS_PER_PAGE` characters, it is rendered at `OCR_DPI` and passed to
   Tesseract; the mean word confidence is stored (0–1). Missing Tesseract degrades
   to empty text rather than crashing.
4. **Normalisation.** CRLF folding, de-hyphenation across line breaks, trailing
   space cleanup, and repeated top/bottom line removal (headers/footers appearing
   on ≥60% of pages).
5. **Chunking is structure-aware, not embedding-based yet.** Paragraphs are
   accumulated to ~`CHUNK_SIZE` tokens with `CHUNK_OVERLAP`, long paragraphs are
   windowed, and heading heuristics set `section`. Every chunk records
   `page_start`/`page_end` and a SHA-256 `chunk_hash`. Phase 7 adds embeddings;
   Phase 8 adds BM25 and contextual retrieval.
6. **Idempotency.** Each run deletes the version's pages and chunks inside a
   tenant transaction before inserting, so a retry converges. Status moves
   `queued → parsing → parsed` (or `failed`), and `ingestion_jobs` records the
   stage, attempts and timings.
7. **Tenant safety.** The worker connects with `APP_DATABASE_URL` and binds
   `app.org_id` for every transaction; RLS applies to workers exactly as it does
   to the API.
8. **Retries.** The Celery task retries up to three times with a 15s delay.
   Permanent failures (encrypted PDF, no text) still surface as `failed`.

## Consequences
- `page_count` and `ocr_used` become real; the document view can show page text.
- `documents.status = parsed` is the hand-off to Phase 7; no document becomes
  `ready` until embeddings exist.
- Local Windows development without Tesseract skips OCR tests; Docker worker
  images install `tesseract-ocr` and `tesseract-ocr-eng`.
- Table extraction (pdfplumber/Unstructured) remains deferred; plain text is
  sufficient for retrieval.

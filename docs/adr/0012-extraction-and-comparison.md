# ADR 0012 — Structured extraction and document comparison

## Status
Accepted (Phase 10)

## Context
Users need more than Q&A: pull the same fields out of many invoices/statements,
and compare contracts or filings aspect by aspect. Both outputs must be
trustworthy and exportable, and LLM failures must not corrupt job state.

## Decision

1. **Two job types, one queue.** `intelligence.extract` and
   `intelligence.compare` run on the existing `report` Celery queue. Rows live in
   `extractions` and `comparisons` (Phase 3 schema) with
   `queued → running → succeeded | failed` status and JSONB results.
2. **Schema-driven extraction.** The client submits a JSON Schema (object at
   the root, ≤50 typed properties, validated with `Draft202012Validator`).
   Every document is answered separately; output is validated with
   `jsonschema.validate`; on `ValidationError` one retry is attempted with the
   validation message, then that document is recorded as an error.
3. **Partial success is explicit.** Per-document entries carry
   `data | error | truncated`; the job is `succeeded` if at least one document
   produced valid data, otherwise `failed`. Errors are preserved in `error`.
4. **Context budgeting.** Chunk text is concatenated in page order with
   `[p.N]` markers up to `EXTRACT_MAX_DOCUMENT_CHARS` /
   `COMPARE_MAX_DOCUMENT_CHARS`; truncation is recorded on the result.
5. **Comparison verification.** The model returns rows of
   `{aspect, values:[{source, value, quote}]}`. Source numbers map to the
   documents in `document_ids` order. Every non-empty quote is matched against
   that document's chunks with the deterministic `quote_supported` helper
   (normalised substring or ≥90% token coverage); verified quotes get the
   chunk's `page`, unverified ones get `verified=false` and `page=null`.
6. **No key, honest failure.** Missing `GEMINI_API_KEY` produces a failed job
   with a clear message instead of fabricated data. Jobs are re-runnable via the
   normal Celery retry path.
7. **Exports.** Extraction results flatten deterministically (title, sorted
   property columns, error) to CSV, XLSX (`openpyxl`, in-memory) and raw JSON.
   Comparison stays in-app for now.
8. **RBAC/tenancy.** Members may create/view/export; all reads and writes use
   `tenant_transaction` and RLS. Audit logs record create and completion.
9. **UI.** `/extract` provides a schema editor (default invoice schema),
   multi-document picker, polling, per-document cards and export buttons.
   `/compare` provides 2–5 document selection, aspect entry, polling and a
   per-aspect table with verified badges and quote/page links.

## Consequences
- Results are deterministic for verification, stochastic only in extraction
  answers; validation and per-item errors make failures debuggable.
- Large documents may be truncated; chunk selection prefers the beginning. A
  map-reduce strategy is a future improvement.
- Excel formulas embedded in extracted strings are written verbatim; sanitising
  is deferred to security hardening (Phase 14).

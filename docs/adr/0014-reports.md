# ADR 0014 — Branded PDF report generation

## Status
Accepted (Phase 12)

## Context
Answers, comparisons and extractions were viewable in-app or exported as
CSV/XLSX, but users needed a shareable, branded document for clients. PDF
rendering must not block requests, must work without system libraries (slim
images), and must stay tenant-private.

## Decision

1. **One report job for three sources.** `POST /reports` accepts
   `{kind: answer | comparison | extraction, source_id, title?}`. Source
   validity and readiness are checked inside the tenant transaction
   (answer must be an assistant message, comparison/extraction must be
   `succeeded`), then a `reports` row is written as `queued`.
2. **Worker rendering.** `report.render` (Celery `report` queue) loads the
   source data, renders the PDF in a thread and uploads it. ReportLab is used
   instead of WeasyPrint so the worker image needs no Pango/Cairo; built-in
   Latin-1 fonts are used and non-encodable characters are replaced
   deterministically (`_clean`).
3. **Document model.** Report builders produce a plain `ReportDocument`
   (title, subtitle, org, metadata pairs, sections with body/bullets/tables),
   which the renderer lays out on A4 with a header ("IntelliDocs" + org), footer
   (timestamp, "Confidential", page number) and branded table styling.
4. **Answer reports** include the question, verified answer, grounding score,
   verification state and each citation with document title, page, verified
   flag and verbatim quote. **Comparison reports** include the summary and an
   aspect × document table with value/quote/verified/page per cell. **Extraction
   reports** get one section per document with a Field/Value table in schema
   order, plus per-document errors and truncation notes.
5. **Private storage.** PDFs are written to
   `orgs/{org_id}/reports/{report_id}.pdf`. Upload uses a short-lived presigned
   PUT (shared with the browser upload path; S3Mock rejects botocore's direct
   `put_object` stream). Downloads use a 5-minute presigned GET via
   `GET /reports/{id}/download`.
6. **State.** Migration 0010 adds `reports.title` and `reports.error`. Status
   moves `queued → running → succeeded | failed`; failures persist the message
   and re-raise for Celery retries. `s3_key` is stored only on success.
7. **UI.** A Reports center lists reports with polling for in-flight jobs and a
   Download button. "Save as PDF report" is available on assistant messages,
   comparison results and extraction results; the toast points to `/reports`.
   Reports are listed at `/reports` (nav + middleware) and through
   `GET /api/v1/reports`.

## Consequences
- Reports are immutable artifacts; regenerating creates a new report row.
- Non-Latin scripts are replaced with `?` in PDFs (ReportLab built-in fonts);
  bundling a Unicode TTF is a future enhancement.
- Retention/hard-deletion of report objects follows the general Phase 14 data
  lifecycle work; no new cleanup job is introduced here.

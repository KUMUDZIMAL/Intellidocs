# ADR 0016 — Security hardening and data-lifecycle finalisation

## Status
Accepted (Phase 14)

## Context
Phases 1–13 built features with security designed in (RLS, CSRF, verification).
Phase 14 closes the remaining gaps found in the ADRs: browser security headers,
a real hard-delete path spanning Postgres, S3 and Pinecone, spreadsheet
formula-injection in exports, and regression tests for tenancy and prompt
injection.

## Decision

1. **API security headers middleware** (`app/core/security_headers.py`):
   nosniff, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`,
   `Permissions-Policy`, and CSP `default-src 'none'; frame-ancestors 'none'`
   for JSON responses. Swagger/OpenAPI paths are exempt because they load
   their own assets. HSTS is added only when `ENV=production`.
   Nginx and Next.js set equivalent headers for the web app; the Next CSP keeps
   `unsafe-inline/eval` until nonce plumbing is added, and is documented as a
   known limitation.
2. **Hard delete pipeline.** `DELETE /documents/{id}?hard=true` (owner/admin)
   marks `deleted_at` and enqueues `maintenance.purge_document` on the `maint`
   queue. The worker deletes, in order: Pinecone vectors by document filter →
   every version's S3 object → the `documents` row (FK cascades remove versions,
   pages, chunks, jobs; citation `chunk_id` becomes NULL). The order makes a
   retry after partial failure safe. If no Pinecone key is configured the vector
   step is logged and skipped so local/dev purges still work. An audit entry
   `document.purged` is written in the final transaction.
3. **Export safety.** `sanitize_export_cell` prefixes cells that begin with
   `= + - @`, tab or CR with `'` before CSV/XLSX generation; raw JSON export is
   unchanged. This closes the formula-injection issue deferred from ADR 0012.
4. **Regression tests.**
   - Tenant audit: every table in `TENANT_TABLES` must have `relrowsecurity` AND
     `relforcerowsecurity` true and a `tenant_isolation` policy; global tables
     must exist.
   - Prompt injection (graph level): a document containing "ignore previous
     instructions" plus an answerer returning fabricated or out-of-range
     citations yields `grounding=0`, `verified=false`, and only evidence-backed
     citation ids; out-of-range sources are dropped.
   - Purge: end-to-end against S3Mock + fake vector store verifies vectors,
     objects, DB rows and audit.
   - Security headers on API responses; docs path exempt from API CSP.
5. **Read-path indexes (migration 0011).** Composite `(org_id, created_at)`
   indexes for usage_events, audit_logs, reports, extractions, comparisons to
   support period/recent listings.
6. **Operational artefacts.** `SECURITY.md` (controls, production checklist,
   limitations), `scripts/load_smoke.py` (concurrent search latency/status
   report), and this ADR.

## Consequences
- Hard deletes are asynchronous and observable through status/audit; a broker
  outage leaves documents soft-deleted until the task is retried/requeued.
- Pagination/index tuning covers the obvious list paths; deeper profiling is an
  operational activity (load smoke script provided).
- Nonce-based CSP, AV scanning and Stripe webhook verification remain explicit
  future work recorded in SECURITY.md.

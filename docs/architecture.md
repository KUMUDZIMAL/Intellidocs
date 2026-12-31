# IntelliDocs Architecture (Phase 1 snapshot)

This document is the working summary of the full blueprint. It grows phase by phase.

## 1. Shape

Modular monolith API + async workers + managed data services.

```mermaid
graph TB
  B[Browser / Next.js] --> NG[Nginx]
  NG --> WEB[Next.js web]
  NG --> API[FastAPI]
  API --> PG[(PostgreSQL + pg_search)]
  API --> RD[(Redis)]
  API --> S3[(S3 / S3Mock)]
  RD --> WK[Celery workers]
  WK --> S3
```

## 2. Runtime topology (Phase 1)

| Service | Port (host) | Purpose |
| --- | --- | --- |
| nginx | 80 | single origin; reverse proxy |
| web | 3000 | Next.js dev/prod server |
| api | 8000 | FastAPI (uvicorn) |
| worker | — | Celery worker (4 queues) |
| beat | — | Celery scheduler |
| postgres | 55432 | ParadeDB image (pg_search + pgvector); 5432 often taken locally |
| redis | 6379 | cache, rate limits, broker |
| s3 | 9090 | S3Mock object storage (AWS S3 in prod) |

## 3. Request path

1. Browser → Nginx (`/`).
2. Nginx proxies `/api/*`, `/health`, `/docs`, `/openapi.json`, `/ws/*` to FastAPI.
3. FastAPI middleware assigns `X-Request-ID`, binds structlog context, emits one access log.
4. `/api/v1/auth/*` issues RS256 access tokens (15 min) plus a Redis-allowlisted refresh
   session; browsers receive httpOnly cookies, API clients may use `Authorization: Bearer`.
5. The principal dependency verifies the JWT *and* that the Redis session still exists, so
   logout revokes immediately. Mutations from cookie clients need `X-CSRF-Token`.
6. Errors are returned as RFC 7807 `application/problem+json`.

## 4. Backend layering (enforced from Phase 3)

`router → service → repository → model`. Routes contain no business logic; repositories are the
only place that touch SQLAlchemy sessions. Services are unit-testable without HTTP.

## 5. Data layer (Phase 3)

- 21 tables across tenancy, documents, intelligence, usage and audit domains.
- Two database roles: owner (`DATABASE_URL`, migrations only) and `intellidocs_app`
  (`APP_DATABASE_URL`, API/workers) with `FORCE ROW LEVEL SECURITY`.
- Tenant context is bound per transaction: `set_tenant()` / `tenant_transaction()`.
- Repositories (`BaseRepository`, `OrgScopedRepository`) are the only ORM entry points.
- See `docs/database.md` and ADR 0004.

## 6. Ingestion and query flow

- Upload: presigned PUT → `commit` → Celery `ingest` → PyMuPDF/Tesseract → normalise → chunk
  → pages/chunks in Postgres → document `parsed`.
- Embeddings: Celery `embed` → Gemini `gemini-embedding-001` → Pinecone namespace `org_{id}`
  → document `ready`.
- Query: optional rewrite → dense (Pinecone) + BM25 (ParadeDB pg_search) → RRF → optional
  Cohere rerank → page-level citations.

## 7. Conversational agents

```mermaid
stateDiagram-v2
  [*] --> Supervisor
  Supervisor --> Condense: question
  Condense --> Retrieve: standalone query
  Supervisor --> Direct: greeting / empty
  Retrieve --> Generate
  Generate --> Verify
  Verify --> Regenerate: grounding below threshold (once)
  Regenerate --> Verify
  Verify --> [*]
  Direct --> [*]
```

- `supervisor` routes deterministically (greeting/empty vs question); no LLM hop.
- `condense` rewrites a follow-up into a standalone retrieval query using recent history (LLM when
  configured, otherwise the raw question).
- `retrieve` calls the Phase 8 hybrid search, filtered to `conversations.doc_scope` when set.
- `generate` asks Gemini for strict JSON (`answer`, verbatim `quotes`, `insufficient_evidence`);
  without a key it falls back to an extractive answer built from the top chunks.
- `verify` is deterministic: normalised substring or ≥90% token coverage per quote. Grounding is
  the verified-citation ratio; one `repair` pass is allowed when it falls below the threshold.
- Conversations and citations persist in Postgres; LangGraph checkpoints use the Postgres saver
  on Linux (MemorySaver on Windows/tests) keyed by conversation id. Long threads roll older turns
  into `conversations.summary` (best-effort, needs the LLM key).
- Transport: `WS /ws/chat/{id}` emits `status → token → citations → done` (or `stopped`/`error`);
  a `{"type":"stop"}` frame cancels before persistence. Regeneration and a synchronous fallback
  run over REST (`POST /conversations/{id}/regenerate`, `POST /conversations/{id}/messages`).

See `docs/adr/` for decisions and `README.md` for the phase roadmap.

## 8. Intelligence jobs

- `intelligence.extract`: schema-validated JSON per document, one retry on validation
  failure, per-document errors and partial success, CSV/XLSX/JSON export.
- `intelligence.compare`: aspect rows with per-document values and verbatim quotes; every
  quote is checked against source chunks and given a page when verified.
- Both run on the `report` Celery queue, persist JSONB results in `extractions` /
  `comparisons`, and are polled by `/extract` and `/compare`.

## 9. Reports

- `POST /reports` (answer | comparison | extraction) queues `report.render` on the `report` queue.
- The worker builds a `ReportDocument`, renders an A4 PDF with ReportLab (branded header/footer,
  citations and comparison/extraction tables) and uploads it to `orgs/{org}/reports/{id}.pdf`.
- Downloads are 5-minute presigned GETs; `/reports` lists jobs with polling and download actions.
- API source: `app/services/reports.py`; see ADR 0014.

## 10. SaaS controls

- **Plans:** `PLAN_LIMITS` in `app/services/usage.py` (free/team/business) with optional
  `subscriptions.limits` overrides; registration/seeding write the limits.
- **Metering:** `usage_counters` (org, YYYY-MM, metric) upserted atomically alongside
  `usage_events`; `record_usage_safe` is best-effort and never breaks requests.
- **Quotas:** `check_quota_in_transaction` returns 402 `quota_exceeded`; enforced on upload intent
  (pages + storage) and chat turns (tokens + queries).
- **Rate limits:** Redis sliding windows on search/chat/intelligence/reports/upload endpoints.
- **Billing scaffold:** plan change is owner-only and gated by `BILLING_ALLOW_PLAN_CHANGE`;
  Stripe checkout/webhooks remain future work.
- **Usage/audit API + UI:** `GET /organizations/{id}/usage`, `/audit-logs`; the Billing settings page
  renders plan selection, usage meters and the audit table.

## 11. Security and lifecycle

- Browser/API security headers are set by `SecurityHeadersMiddleware` (API), Nginx and Next.js.
- `DELETE /documents/{id}?hard=true` queues `maintenance.purge_document`, which removes Pinecone
  vectors, S3 objects, then database rows (FK cascades) in retry-safe order.
- Every tenant table must keep `FORCE ROW LEVEL SECURITY` and a `tenant_isolation` policy
  (enforced by an integration test); prompt-injection and export-formula guards are unit tested.
- See `SECURITY.md` and ADR 0016 for controls, checklist and known limitations.

## 12. Configuration

All settings are read through `app/core/config.py` (pydantic-settings) from environment variables
or a local `.env`. Template: `.env.example`. Provider keys are empty placeholders in Phase 1.

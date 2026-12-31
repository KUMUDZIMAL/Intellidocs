# ADR 0015 — Usage metering, plan limits and SaaS controls

## Status
Accepted (Phase 13)

## Context
The platform served multiple organizations but never measured consumption, so
free/team/business limits could not be enforced, abuse was only bounded on auth
endpoints, and there was no audit view for owners. Stripe is not integrated yet.

## Decision

1. **Periodic counters + append-only events.** `usage_counters` (org, period
   `YYYY-MM`, metric, used) is upserted atomically
   (`INSERT … ON CONFLICT … SET used = used + excluded.used`) while
   `usage_events` records each contribution with metadata. Both are tenant-scoped
   via RLS. Metering is best-effort: `record_usage_safe` runs in its own
   transaction and swallows failures so user requests never break.
2. **What is metered.**
   - `pages` — per parsed document (`ingest_document`).
   - `embedding_tokens` — chunk text at embed time, plus the rewritten query at
     search time (estimated with `estimate_tokens`, ~4 chars/token).
   - `queries` — every search and chat turn.
   - `llm_tokens` — chat turns (question + evidence + history + answer) and
     extraction/comparison prompts + responses (estimated).
   - `rerank_calls` — number of reranked candidates when Cohere ran.
3. **Plan limits.** `PLAN_LIMITS` (free 200 pages / 100k tokens / 2 GB, team
   5,000 / 2M / 50 GB, business 50,000 / 20M / 500 GB); a subscription's
   `limits` JSON may override pages, tokens, storage_bytes or queries.
   `get_effective_limits` merges plan defaults with overrides. Registration and
   seeding now write these limits.
4. **Enforcement.** `check_quota_in_transaction` raises `402 quota_exceeded`
   (AppError) when `used + adding >= limit`:
   - upload intent checks pages;
   - chat turns check tokens and queries before persisting the user message;
   - storage is checked at upload intent against the summed version bytes;
   - extraction/comparison/report requests are rate-limited, not quota-gated.
5. **Endpoint rate limits.** Redis sliding-window limiter in
   `app/core/rate_limit.py` (`RATE_LIMIT_ENABLED`, per-endpoint configurable):
   search 30/min, chat 20/min, intelligence 10/min, reports 10/min, upload
   30/min per user-org. Auth endpoints keep their own limiter.
6. **Subscription scaffold.** `GET /organizations/{id}/subscription`.
   `POST /organizations/{id}/subscription/plan` is owner-only and applies the
   plan defaults; it is guarded by `BILLING_ALLOW_PLAN_CHANGE` so production can
   disable it until Stripe checkout/webhooks are wired. No card data is ever
   stored here.
7. **Usage + audit API and UI.** `GET /organizations/{id}/usage?period=` returns
   counters vs limits (members allowed). `GET /organizations/{id}/audit-logs`
   is owner/admin. The Billing settings page shows the plan selector (owner),
   usage meters, and the audit table (admins only); the audit fetch degrades to
   a restricted note on 403.

## Consequences
- Quotas are soft at the boundary of a single request: generation can slightly
  overshoot the token limit before the next request is blocked; acceptable for
  MVP and safe against runaway usage.
- Token counts are estimates until provider usage metadata is integrated.
- Metering failures are observable only via structured logs (`usage_record_failed`).
- Upgrading changes limits immediately (dev flow); existing usage array remains
  and can still exceed the new lower limit until the period resets.

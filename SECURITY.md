# Security Policy — IntelliDocs

## Reporting a vulnerability
Email the maintainers privately (replace this placeholder with a monitored address before GA).
Please include reproduction steps and the affected endpoint/version. Do not open public issues for
security reports. Target response: 2 business days.

## Implemented controls (as of Phase 14)

| Area | Control |
| --- | --- |
| Passwords | Argon2id (64 MiB, t=3, p=4), min 12 chars + digit + letter, common-password blocklist |
| Sessions | RS256 access (15 min) + rotating refresh (30 d) allowlisted in Redis; revoke-all on reset; session checked on every request and WebSocket connect |
| Cookies / CSRF | httpOnly `id_access`/`id_refresh`, readable `id_csrf` double-submit; `SameSite=Lax`; Bearer requests exempt; mutations require `X-CSRF-Token` |
| Rate limiting | Redis sliding windows on auth, search, chat, intelligence, reports and upload endpoints |
| Tenancy | Non-superuser app role, `ENABLE`+`FORCE ROW LEVEL SECURITY` with `tenant_isolation` policy on every tenant table; CI asserts flags/policies; app also filters by `org_id` |
| Uploads | Presigned PUT only, PDF-only, size cap, SHA-256 intent, HEAD verification on commit, tenant-scoped keys |
| AI safety | Deterministic citation verification (verbatim / ≥90% token coverage) after every answer and comparison; unknown evidence sources dropped; extractive fallback without an LLM key |
| Prompt injection | Document text is treated as untrusted data; citations must reference provided evidence; fabricated quotes are flagged `verified=false` (unit tested) |
| Exports | CSV/XLSX cells beginning with `= + - @`, tab or CR are prefixed with `'` (formula-injection guard) |
| Deletion | Soft delete + `?hard=true` queues `maintenance.purge_document`: vector deletion → S3 objects → DB rows (FK cascades) → audit; idempotent retry order |
| Headers | API: nosniff, X-Frame-Options DENY, Referrer-Policy no-referrer, Permissions-Policy, CSP `default-src 'none'` (docs exempt), HSTS in production. Web/Nginx: same headers + Next CSP |
| Secrets | `.env` git-ignored, `.secrets/` ignored, CI gitleaks pre-commit hook; provider keys optional at boot |

## Production checklist
- TLS at the edge; set `ENV=production`, `COOKIE_SECURE=true`, HSTS (Nginx header enabled).
- Provide `JWT_PRIVATE_KEY`/`JWT_PUBLIC_KEY`, rotate on incident; never ship `.secrets/`.
- Use a non-superuser AWS role for S3, private bucket with SSE-KMS + block-public-access.
- Run migrations as a one-off task before deploy; never expose `/docs` in production (automatic).
- Put WAF/CloudFront in front of the ALB; enable Sentry/OTel endpoints.
- Stripe: keep `BILLING_ALLOW_PLAN_CHANGE=false` in production until webhooks are implemented.

## Known limitations / deferred
- Next.js CSP allows `'unsafe-inline'`/`'unsafe-eval'` for framework bundles; nonce-based CSP is a
  future hardening step.
- Token usage is estimated from characters, not provider billing metadata.
- LangGraph checkpoint tables (Postgres saver) are internal and created by the library, not via
  Alembic; they are not exposed by the API.
- PDF export uses built-in fonts (non-Latin text becomes `?`).
- No antivirus scan on upload and no WAF rules in-repo yet.

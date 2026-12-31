# ADR 0005 — Authentication architecture

## Status
Accepted (Phase 4)

## Context
The platform serves multiple organizations and must keep sessions revocable,
tokens out of JavaScript, and tenant identity inside every request. Auth.js was
considered but its encrypted JWE is awkward to verify in Python.

## Decision

1. **FastAPI owns identity.** Registration, login, refresh, logout and password
   reset live in `/api/v1/auth`. Next.js is a client only.
2. **RS256 JWTs.**
   - Access: 15 minutes, claims `sub`, `org`, `role`, `sid`, `typ=access`.
   - Refresh: 30 days, `typ=refresh`, the `sid` is an allowlist entry in Redis.
   - Development keypairs are generated into `apps/api/.secrets` (git-ignored);
     production supplies `JWT_PRIVATE_KEY` / `JWT_PUBLIC_KEY`.
3. **Redis session store.** Refresh sessions are single-source-of-truth:
   `auth:refresh:{sid}` carries the user/org binding, `auth:user_sessions:{uid}`
   enables "revoke all". Rotation deletes the old `sid` on every refresh, so a
   replayed refresh token fails.
4. **Cookies + bearer.** Browsers get `id_access` / `id_refresh` (httpOnly,
   SameSite=Lax) and `id_csrf` (readable, double-submit). API clients may send
   `Authorization: Bearer`.
5. **CSRF.** Cookie-authenticated mutations must echo `id_csrf` in
   `X-CSRF-Token`; bearer requests are exempt.
6. **Password handling.** Argon2id (64 MiB, t=3, p=4), minimum 12 characters
   with a letter and a digit, common-password blocklist.
7. **Identity-scoped RLS.** Migration 0003 adds `app.user_id`; a user may read
   their own memberships and organizations without already having a tenant.
   Migration 0004 hardens every predicate with `NULLIF(..., '')` because an
   expired transaction-local setting reads back as an empty string.
8. **Registration provisioning.** A new user gets an organization, owner
   membership, `General` workspace and a free subscription in one tenant
   transaction; the org id is generated first so `id = app.org_id` passes RLS.
9. **Email.** Phase 4 logs verification/reset links to the outbox (structlog).
   SES/SMTP arrives in Phase 15.

## Consequences
- A revoked session is rejected on the next request because the principal
  dependency checks the Redis allowlist (not just JWT expiry).
- Access tokens are not refreshed automatically in this phase; the frontend
  calls `/auth/refresh` on 401 in a later phase. The refresh endpoint is ready.
- Google OAuth is implemented but returns 503 until client credentials exist.
- Rate limiting for login/register/reset uses Redis counters and can be disabled
  in tests with `AUTH_RATE_LIMIT_ENABLED=false`.

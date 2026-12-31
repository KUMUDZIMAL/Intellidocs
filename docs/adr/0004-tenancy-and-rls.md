# ADR 0004 — Tenancy, RLS and the app role

## Status
Accepted (Phase 3)

## Context
IntelliDocs is multi-tenant. A single missed `WHERE org_id = ...` becomes a
cross-customer data leak. Application-level filtering alone is not defensible for
CA/legal customers.

## Decision

1. **Two database roles.**
   - `DATABASE_URL` — owner/superuser, used only by Alembic migrations.
   - `APP_DATABASE_URL` — `intellidocs_app`, `NOSUPERUSER NOBYPASSRLS`, used by
     the API and Celery workers.
2. **Row level security.** Every tenant table gets
   `ENABLE` + `FORCE ROW LEVEL SECURITY` with policy `tenant_isolation`:
   `org_id = current_setting('app.org_id', true)::uuid`
   (`organizations` uses `id` instead). Missing context yields zero rows.
3. **Transaction-scoped context.** `set_tenant(session, org_id)` calls
   `set_config('app.org_id', <uuid>, true)` so the value is local to the
   transaction and cannot leak across pooled connections.
4. **Defense in depth.** Repositories additionally filter by `org_id`
   (`OrgScopedRepository.scoped`).

## Consequences
- Cross-tenant reads and writes are rejected by PostgreSQL, verified by
  integration tests that connect with the *app* role.
- Provisioning a new organization must use the owner connection (or set
  `app.org_id` to the new id before insert); Phase 4 will own that path.
- Workers must call `set_tenant` before touching tenant data.
- `users` is global; access is mediated through `memberships`.

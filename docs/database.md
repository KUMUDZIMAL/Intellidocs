# Database Guide

## Roles

| Env var | Role | Used by | RLS |
| --- | --- | --- | --- |
| `DATABASE_URL` | owner/superuser (`intellidocs`) | Alembic only | bypassed |
| `APP_DATABASE_URL` | `intellidocs_app` | API, workers | enforced |

Never point application code at `DATABASE_URL`: superusers bypass RLS entirely,
even with `FORCE ROW LEVEL SECURITY`.

## Migrations

```powershell
# Host (compose Postgres published on 55432)
$env:DATABASE_URL="postgresql+asyncpg://intellidocs:intellidocs@localhost:55432/intellidocs"
cd apps/api
..\..\.venv\Scripts\python.exe -m alembic upgrade head
```

```powershell
# Inside containers after `docker compose up -d`
docker compose run --rm api alembic upgrade head
```

Migrations:

- `0001_initial_schema` — 21 tables, indexes, FKs (circular `documents.current_version_id`
  constraint created after both tables).
- `0002_app_role_and_rls` — creates the app role, grants, enables FORCE RLS and policies.

Policy: migrations are hand-reviewed, run as a one-off task before deploys, and must be
backward compatible.

## Tenant context

```python
from app.db.tenant import set_tenant

async with session.begin():
    await set_tenant(session, org_id)
    rows = await DocumentRepository(session, org_id).list()
```

`set_config(..., is_local=true)` keeps the value transaction-scoped. Outside a transaction
the setting is discarded.

## Repositories

- `BaseRepository[Model]` — non-tenant tables only (e.g. organizations, users).
- `OrgScopedRepository[Model]` — mandatory `org_id`; `scoped()` adds the filter.
- Repositories are the only layer issuing ORM statements (ADR 0002).

## Seed

```powershell
docker compose run --rm api python scripts/seed.py
```

Creates `Acme Advisory` (team plan), `demo@intellidocs.app` (password `DemoPassword123`) and a `General`
workspace. Idempotent.

## Testing

Integration tests need both URLs and skip cleanly otherwise:

```powershell
$env:TEST_DATABASE_URL="postgresql+asyncpg://intellidocs:intellidocs@localhost:55432/intellidocs"
$env:TEST_APP_DATABASE_URL="postgresql+asyncpg://intellidocs_app:intellidocs_app@localhost:55432/intellidocs"
cd apps/api
..\..\.venv\Scripts\python.exe -m pytest
```

CI runs a `paradedb/paradedb:0.28.0-pg16` service container with the same env vars.

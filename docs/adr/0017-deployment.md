# ADR 0017 — Production packaging and delivery

## Status
Accepted (Phase 15)

## Context
Development compose (bind mounts, S3Mock, dev S3 endpoints) and the pnpm/dev Next
server were not suitable for production. The platform needed immutable images,
fail-fast production config, an ordered rollout with migrations, and operational
documentation.

## Decision

1. **Immutable images with dev/prod targets.** `api.Dockerfile` and
   `web.Dockerfile` expose `dev` and `prod` targets; the worker image installs
   Tesseract and runs Celery. Production compose builds `prod` targets and
   wires `intellidocs-api:${TAG}` / `intellidocs-web:${TAG}` /
   `intellidocs-worker:${TAG}` so CI can tag by commit SHA.
2. **`docker-compose.prod.yml`** assumes managed Postgres/Redis/S3 via
   `.env.prod` (`env_ignore_empty=True` keeps blank optional values as defaults).
   `ENV=production`, secure cookies, JSON logs and CORS origin are forced via the
   shared anchor. A one-off `migrate` service (`alembic upgrade head`) gates
   `api`/`worker` startup with `service_completed_successfully`; healthchecks
   for api/web; nginx depends on healthy upstreams.
3. **TLS.** Behind ALB/CloudFront the container serves HTTP via
   `infra/nginx/nginx.conf`. For direct-TLS compose hosts,
   `infra/nginx/nginx.prod.conf` redirects :80→:443, enables HSTS and reads
   certs from `infra/nginx/certs/`.
4. **CI/CD split.** `ci.yml` (all pushes/PRs) keeps lint/types/tests,
   frontend build, and compose validation for both dev and prod files
   (using `.env.prod.example`). `deploy.yml` (main/manual) builds and pushes
   api/web/worker images to GHCR with SHA + `latest` tags and BuildKit cache; an
   OIDC-only deploy job (gated by `vars.DEPLOY_ENABLED`) runs the migration
   task, force-deploys four ECS services, and waits for stability.
5. **Environment template and smoke.** `.env.prod.example` lists required
   variables (owner vs app DB URLs, TLS Redis, bucket/region, JWT keys, AI keys,
   `PUBLIC_ORIGIN`, `BILLING_ALLOW_PLAN_CHANGE=false`). `scripts/smoke.py`
   verifies health → login → me → workspaces → usage after deploy.
6. **Docs.** `docs/deployment.md` (topology, bootstrap, config checklist,
   observability, backup/rebuild, cost) and
   `docs/runbooks/operations.md` (deploy, rollback, restore, tenant deletion,
   incident checks, key rotation) are the operational source of truth.

## Consequences
- Rollback = previous task-definition revision or previous SHA image; schema
  rollbacks need explicit planning (migrations are kept backward compatible).
- RDS does not ship ParadeDB's `pg_search`; production must either run
  ParadeDB/Postgres with the extension or rely on the built-in `tsvector`
  fallback documented in ADR 0009/deployment guide.
- The deploy workflow pushes to GHCR; ECS task definitions must reference the
  same SHA tag (documented as a deploy-time parameter).
- No live AWS rollout was executed here; compose configs, Nginx syntax, image
  build definitions and the smoke path were validated locally.

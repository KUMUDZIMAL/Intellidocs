# Operations Runbook

## First boot / upgrade (compose)
```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml pull
docker compose --env-file .env.prod -f docker-compose.prod.yml run --rm migrate
# or: up -d migrate  (one-off service exits after migrations)
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d
python -m scripts.smoke --base-url "$PUBLIC_ORIGIN"
```

## Deploy (ECS)
1. Merge to `main` → `deploy.yml` builds images, runs the migrate task, rolls services.
2. Watch: `aws ecs wait services-stable --cluster "$ECS_CLUSTER" --services intellidocs-api intellidocs-web`.
3. Run `scripts/smoke.py` against the public origin; check `/health` shows
   `database: ok`, `redis: ok` and `/analytics` stays green.

## Rollback
- **App**: redeploy the previous task definition revision (or re-tag the last good SHA image):
  `aws ecs update-service --cluster ... --service ... --task-definition <family>:<rev>`.
- **Migrations are forward-only** in practice: Alembic downgrades exist and were round-trip tested
  (`alembic downgrade -1`), but destructive schema changes need a dedicated rollback plan. Keep
  migrations backward compatible for one release.
- **Compose**: `docker compose ... up -d --force-recreate` after checking out the previous tag.

## Restore / disaster recovery
- **Postgres**: RDS PITR to a new instance, repoint `DATABASE_URL`/`APP_DATABASE_URL`; verify the
  `intellidocs_app` role and RLS policies exist (`alembic current` = head).
- **S3**: object version restore; objects are immutable per document version. Missing PDFs are
  marked failed on reprocess.
- **Pinecone**: create/replace index (dim 1536, cosine) and re-embed:
  `python -m scripts.reindex --org-id <uuid> --inline` per organization (or queued without `--inline`).

## Delete a tenant's data
1. Soft delete documents (admin) or hard delete (`DELETE /documents/{id}?hard=true`) per document.
2. For full tenant removal, delete organization row as owner (cascades tenant data); remove S3
   prefix `orgs/{org_id}/` and Pinecone namespace `org_{org_id}` manually, then purge Redis
   `auth:*` sessions for its users. Audit rows are removed with the cascade — export first if
   needed.

## Incident quick checks
- `/health` 503 → database down or wrong `APP_DATABASE_URL`; 200 `degraded` → Redis down.
- Chat/parse stalled → check Redis broker and worker service logs; reprocess document from its page.
- Embedding failures → verify `GEMINI_API_KEY` quota and Pinecone index dimension (1536).
- Report/extraction failed → job row error (`/reports`, `/extract`) has the persisted message.
- Sessions all invalid → JWT keys changed; users must sign in again (expected on rotation).

## Key rotation
1. Gemini/Pinecone/Cohere: add new key in Secrets Manager, update task env, redeploy api + worker.
2. JWT: generate new RS256 pair, inject, redeploy; flush Redis `auth:refresh:*` and `auth:user_sessions:*`
   to force re-login.
3. DB app role password: rotate in RDS + Secrets Manager, then run `ALTER ROLE intellidocs_app ...`
   via migrate task, redeploy.

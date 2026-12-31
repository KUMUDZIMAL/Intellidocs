# IntelliDocs — Deployment Guide (AWS)

This is the production blueprint for the single-region MVP. The same images run locally via
`docker-compose.prod.yml`.

## 1. Topology

```
Route53 → CloudFront (TLS, static caching) → ALB (WAF optional)
                                                 ├── /api, /ws, /health, /docs → ECS service: api (Fargate)
                                                 └── /*                          → ECS service: web (Fargate)
ECS services: api | web | worker (Celery, Tesseract) | beat (Celery scheduler)
One-off task: migrate (alembic upgrade head) — run by CI before rolling services
RDS PostgreSQL 16 + pg_search/pgvector (Multi-AZ)      ElastiCache Redis (TLS)
S3 bucket (private, SSE-KMS, versioning)               Pinecone serverless (prod index, dim 1536)
Secrets Manager → task env (JWT keys, Gemini/Pinecone/Cohere keys, DB URLs)
CloudWatch Logs + alarms; Sentry/OTel optional
```

Notes:
- **Nginx in production** is only needed if you self-host on EC2; behind an ALB use the default
  `infra/nginx/nginx.conf` only in compose-based deployments. ALB listeners do TLS termination, so
  the container can serve plain HTTP on port 80. Direct-TLS compose deployments switch to
  `infra/nginx/nginx.prod.conf` and mount `fullchain.pem`/`privkey.pem`.
- WebSockets: enable ALB **stickiness** on the `api` target group (or configure Redis fan-out,
  which is already used for rate limits/sessions) and raise idle timeout to ≥ 300 s.
- The ECS **worker** task definition needs more CPU/memory than the API (PyMuPDF, Tesseract,
  ReportLab); start at 1 vCPU / 2 GB, concurrency 2.
- The API connects with `APP_DATABASE_URL` (non-superuser, RLS enforced); only the `migrate` task
  uses the owner `DATABASE_URL`.
- Postgres needs the `pg_search` extension. RDS does not ship ParadeDB's `pg_search`; use a
  ParadeDB container on ECS/EC2, or point `DATABASE_URL` at ParadeDB and keep RDS for the rest —
  or accept the built-in `tsvector` fallback (migration 0007 keeps it available). Decide before
  provisioning. Pinecone is unaffected.

## 2. First-time setup

1. **ECR**: create repositories `intellidocs-api`, `intellidocs-web`, `intellidocs-worker` (the
   deploy workflow pushes `ghcr.io/...` images; mirror them or switch the workflow registry).
2. **RDS**: Postgres 16, Multi-AZ, encrypted, private subnets, automated backups (PITR ≥ 7 days).
   Create the database `intellidocs`, the owner role for migrations, then run the migrate task so
   the `intellidocs_app` role and RLS exist.
3. **ElastiCache Redis**: TLS enabled, auth token in Secrets Manager; use `rediss://` URLs.
4. **S3**: one bucket per environment, block public access, SSE-KMS, versioning, lifecycle rule
   for old report/object versions. Task IAM role gets `s3:GetObject/PutObject/DeleteObject/HeadObject`.
5. **Pinecone**: create an index named `intellidocs-prod`, dimension **1536**, metric **cosine**,
   namespace-per-org is used automatically.
6. **Secrets Manager**: `intellidocs/{env}/database`, `.../jwt-private`, `.../jwt-public`, `.../ai-keys`.
   Inject them in the ECS task definition (`secrets` block); never bake them into images.
7. **ECS**: cluster, four services plus a `migrate` task-definition family (same image, `api`
   container name so CI can override `command`).

## 3. CI/CD (GitHub Actions)

- `.github/workflows/ci.yml` — lint, type-check, unit + integration tests (Postgres/Redis/S3Mock),
  frontend build/tests, compose validation on every push and PR.
- `.github/workflows/deploy.yml` — on `main`: builds and pushes three images to GHCR tagged with
  the commit SHA; when `vars.DEPLOY_ENABLED == 'true'`, assumes `secrets.AWS_ROLE_ARN` via OIDC,
  runs the migration task, forces a new deployment of api/web/worker/beat, and waits for stability.
- Required variables: `DEPLOY_ENABLED`, `AWS_REGION`, `ECS_CLUSTER`, `MIGRATION_TASK_FAMILY`,
  `PRIVATE_SUBNETS`, `SECURITY_GROUPS`. Required secret: `AWS_ROLE_ARN`.
- Point the ECS task definitions at the SHA-tagged image (via a deploy step or image-tag param) so
  rollbacks are a one-line change.

## 4. Compose-based production (single EC2 / ECS EC2)

```bash
cp .env.prod.example .env.prod     # fill secrets; PUBLIC_ORIGIN=https://your.domain
docker compose --env-file .env.prod -f docker-compose.prod.yml build
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d migrate
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d
docker compose --env-file .env.prod -f docker-compose.prod.yml run --rm api python -m scripts.seed
```

Then verify: `python -m scripts.smoke --base-url https://your.domain` (from a host with the venv
or `docker compose ... run --rm -e SMOKE_BASE_URL=... api python -m scripts.smoke`).

## 5. Configuration checklist (production)

- `ENV=production` (disables `/docs`, enables HSTS headers at the edge).
- `COOKIE_SECURE=true`, `PUBLIC_ORIGIN` = exact web origin, `COOKIE_DOMAIN` left empty.
- `JWT_PRIVATE_KEY`/`JWT_PUBLIC_KEY` from Secrets Manager; rotate on incident (all sessions die
  because refresh sids are still valid only for the old key? — revoke-all via Redis flush of `auth:*`).
- `CHAT_CHECKPOINTER=true`, Linux containers (Postgres checkpointer works; first chat creates
  LangGraph checkpoint tables).
- `BILLING_ALLOW_PLAN_CHANGE=false` until Stripe checkout/webhooks are implemented.
- `RATE_LIMIT_ENABLED=true`; tuning via `*_RATE_LIMIT_PER_MIN` env vars.
- `LLM_PROVIDER=gemini` with a **paid** Gemini key for production data (free-tier inputs may be
  used for product improvement), `EMBEDDING_DIM=1536`.
- `RERANK_ENABLED=true` with `COHERE_API_KEY`, otherwise RRF-only works.

## 6. Observability & backups

- Logs: structured JSON (`LOG_JSON=true`) → CloudWatch Logs; set alarms on 5xx rate, `/health`
  failures, worker queue depth (Celery/Redis `llen`), and report/extraction failures.
- Metrics/UI: `/analytics` (retrieval stats), `/settings/billing` (usage + audit).
- Backups: RDS PITR, S3 versioning + lifecycle; Pinecone can be rebuilt from Postgres chunks via
  `python -m scripts.reindex --org-id <id> --inline` (run in the worker task).
- Key rotation: update Secrets Manager version, redeploy api/worker; rotate JWT keys only with a
  planned sign-out (all sessions invalid).

## 7. Cost sketch (monthly, small prod)

RDS Multi-AZ db.t4g.medium ≈ $120, ElastiCache cache.t4g.small ≈ $30, ECS Fargate 4 tasks ≈
$120–160, ALB/CloudFront ≈ $30, S3 ≈ $10, Pinecone Standard ≈ $70+, Gemini paid usage variable.
See §18 of the original blueprint for levers (cheap routing model, rerank top-N, quotas, batch embeddings).

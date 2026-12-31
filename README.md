# IntelliDocs

Agentic AI-powered document intelligence SaaS platform.

> **Status: Phase 15 complete (production delivery).** Immutable api/web/worker images, production
> compose with migration gating, GHCR + OIDC ECS deploy workflow, TLS Nginx variants, smoke test and runbooks.
> See the phase table below.

## Stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js 15 (App Router), TypeScript, Tailwind CSS, Shadcn UI |
| Backend | Python 3.11, FastAPI, Pydantic v2 |
| Async | Celery + Redis (queues: `ingest`, `embed`, `report`, `maint`) |
| Data | PostgreSQL (ParadeDB image: `pg_search` + `pgvector`), Redis |
| Storage | S3-compatible (S3Mock locally, AWS S3 in prod) |
| AI | Gemini free tier (LLM + embeddings), Pinecone, Cohere rerank (optional) |
| Edge | Nginx single origin (`/` → web, `/api` + `/health` + `/ws` → api) |

## Prerequisites

- Node.js 20+ and pnpm 9+
- Python 3.11+
- Docker Desktop (Compose v2)

## Quick start

```powershell
Copy-Item .env.example .env      # or: .\scripts\bootstrap.ps1
docker compose up -d --build

# one-time: schema + demo data
docker compose run --rm api alembic upgrade head
docker compose run --rm api python -m scripts.seed
```

After migrations, a demo account exists: `demo@intellidocs.app` / `DemoPassword123` (development only,
override with `SEED_DEMO_PASSWORD`).

Then open:

| URL | Service |
| --- | --- |
| http://localhost | Web app (via Nginx) |
| http://localhost/health | Web health page |
| http://localhost/docs | FastAPI OpenAPI docs |
| http://localhost:9090 | S3Mock (object storage) |
| http://localhost:8000 | API direct |
| http://localhost:3000 | Web dev server direct |

Gemini (`GEMINI_API_KEY`) and Pinecone (`PINECONE_API_KEY`) are required for embeddings and
retrieval. Without them, uploads still parse and stop at `parsed`. Cohere reranking is optional.
Local object storage credentials default to `intellidocs` / `intellidocs-secret`.

## Local development without Docker

```powershell
# frontend
pnpm install
pnpm --filter web dev

# backend
cd apps/api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

## Project layout

```
apps/web        Next.js frontend
apps/api        FastAPI service (app/, tests/, migrations/, scripts/)
workers/        Celery app + queue topology
packages/shared generated OpenAPI schema (scripts/export-openapi.py)
infra/          Dockerfiles, Nginx config
docs/           architecture.md, database.md, design-system.md, ADRs
scripts/        bootstrap + tooling
```

## Quality gates

```powershell
# backend (from apps/api)
ruff check . ; ruff format --check . ; mypy app ; pytest

# frontend (repo root)
pnpm --filter web lint ; pnpm --filter web typecheck ; pnpm --filter web test ; pnpm --filter web build
```

CI (`.github/workflows/ci.yml`) runs the same checks on every push and pull request.

## Deployment

- Production compose: `cp .env.prod.example .env.prod`, fill secrets, then
  `docker compose --env-file .env.prod -f docker-compose.prod.yml up -d` (the `migrate` service runs first).
- Post-deploy check: `python -m scripts.smoke --base-url https://your.domain` (from `apps/api`).
- AWS topology, CI/CD variables, backups and the config checklist: `docs/deployment.md`.
- Deploy/rollback/restore/incident/key-rotation procedures: `docs/runbooks/operations.md`.

## Reindexing

```powershell
docker compose run --rm api python -m scripts.reindex --org-id <organization-uuid>
# or run inline: --inline
```

## Chat and WebSockets

The chat streams over `/ws/chat/{conversation_id}` (proxied by Nginx in Docker). When running
`pnpm dev` without Nginx, set `NEXT_PUBLIC_WS_URL=ws://localhost:8000` in `apps/web/.env.local`
so the browser can reach the API directly; otherwise the UI falls back to the REST turn endpoint.
Without `GEMINI_API_KEY`, answers are extractive but still citation-verified.

## Evaluating retrieval

```powershell
docker compose run --rm api python -m scripts.eval_rag `
  --org-id <organization-uuid> --workspace-id <workspace-uuid>
# add --no-gate to report without failing the process
```

Golden questions live in `apps/api/tests/fixtures/golden_retrieval.json`; edit or point
`--fixtures` at your own set. Metrics: recall@k, MRR, page validity, term coverage.
Telemetry aggregates are available in the app at `/analytics` and via
`GET /api/v1/organizations/{id}/retrieval/stats`.

## Roadmap

| Phase | Scope | Status |
| --- | --- | --- |
| 1 | Project init, Docker stack, CI, health checks | ✅ |
| 2 | Frontend foundation & design system | ✅ |
| 3 | Backend foundation & database (models, Alembic, RLS) | ✅ |
| 4 | Authentication & user management | ✅ |
| 5 | Orgs, workspaces, upload & secure storage | ✅ |
| 6 | PDF parsing & OCR | ✅ |
| 7 | Embeddings & Pinecone | ✅ |
| 8 | Advanced RAG & hybrid search | ✅ |
| 8.5 | Observability & eval harness | ✅ |
| 9 | LangGraph multi-agent core | ✅ |
| 10 | Multi-document intelligence (compare, extract) | ✅ |
| 11 | Conversational workspace polish | ✅ |
| 12 | Reports & exports | ✅ |
| 13 | Multi-tenant SaaS capabilities | ✅ |
| 14 | Security hardening, testing, optimization | ✅ |
| 15 | Dockerization, CI/CD & deployment | ✅ |

## Security notes

- Never commit `.env` or provider keys.
- The Gemini **free** tier may use inputs for product improvement — use synthetic/sample documents in development, never real client files.
- All object storage is private; access is via short-lived presigned URLs (Phase 5).

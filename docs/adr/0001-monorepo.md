# ADR 0001 — Monorepo with pnpm workspace

## Status
Accepted (Phase 1)

## Context
IntelliDocs ships a Next.js frontend and a Python FastAPI backend that share API contracts and a
deployment pipeline. Separate repositories would require versioned contract packages and duplicated
CI.

## Decision
Use a single repository with a pnpm workspace for JS packages (`apps/web`, `packages/shared`) and a
plain Python package layout for the API and workers.

## Consequences
- One CI pipeline, one Docker Compose stack, atomic contract changes.
- `packages/shared/openapi.json` is generated from FastAPI so the frontend can derive types.
- Python tooling is isolated per-directory (`apps/api/pyproject.toml`).

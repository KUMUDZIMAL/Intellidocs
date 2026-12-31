# ADR 0003 — Nginx as the single origin

## Status
Accepted (Phase 1)

## Context
Running Next.js on `:3000` and FastAPI on `:8000` creates CORS complexity, cookie-domain issues, and
a split origin for WebSockets. Auth uses httpOnly cookies, which are sensitive to origin mismatches.

## Decision
Nginx fronts both services on one origin:
- `/` → web
- `/api`, `/health`, `/docs`, `/openapi.json` → api
- `/ws/` → api with WebSocket upgrade headers

## Consequences
- No CORS in the browser path; cookies are same-site.
- WebSocket upgrade configuration exists from Phase 1 (needed in Phase 9).
- Production can replace Nginx with ALB + CloudFront while preserving path routing.
- `client_max_body_size` is set to 100 MB to match the upload limit; large uploads still go
  directly to S3 via presigned URLs in Phase 5.

# IntelliDocs Deployment

- `docs/deployment.md` — AWS topology, first-time setup, CI/CD variables, production config checklist,
  observability, backups and cost sketch.
- `docs/runbooks/operations.md` — upgrade, deploy, rollback, restore, tenant deletion, incident
  checks and key rotation.
- `.github/workflows/deploy.yml` — GHCR image builds and optional ECS rollout (OIDC).
- `docker-compose.prod.yml` + `.env.prod.example` — single-host production compose.
- `infra/nginx/nginx.conf` — HTTP behind ALB/CloudFront; `nginx.prod.conf` — direct TLS (certs in
  `infra/nginx/certs/`).
- `apps/api/scripts/smoke.py` — post-deploy verification (`python -m scripts.smoke --base-url ...`).

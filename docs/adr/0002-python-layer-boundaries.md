# ADR 0002 — Backend layering: router → service → repository

## Status
Accepted (Phase 1)

## Context
FastAPI makes it easy to put queries and business logic directly in route handlers. That pattern
becomes untestable and leaks tenancy rules as the platform grows.

## Decision
- **Routers** validate/parse and delegate.
- **Services** own business logic, authorization decisions, and orchestration (including LangGraph).
- **Repositories** are the only layer issuing SQLAlchemy queries and always require `org_id` scope.

## Consequences
- Unit tests can target services with fakes; integration tests target repositories.
- Tenant scoping has one enforcement point per table.
- Slightly more boilerplate per feature, accepted for long-term maintainability.

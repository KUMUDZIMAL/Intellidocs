"""Harden RLS predicates against empty custom settings.

After a transaction-local ``set_config(..., true)`` ends, PostgreSQL falls back
to the session value of the custom parameter, which is the empty string rather
than NULL. Casting ``''`` to uuid raises. Every predicate therefore wraps the
setting in ``NULLIF(..., '')``.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-11 15:40:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op


revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_POLICY = "tenant_isolation"
_TENANT_TABLES: tuple[str, ...] = (
    "organizations",
    "memberships",
    "invitations",
    "workspaces",
    "documents",
    "document_versions",
    "pages",
    "chunks",
    "ingestion_jobs",
    "conversations",
    "messages",
    "message_citations",
    "extractions",
    "comparisons",
    "reports",
    "usage_events",
    "usage_counters",
    "subscriptions",
    "api_keys",
    "audit_logs",
)
_ORG = "NULLIF(current_setting('app.org_id', true), '')::uuid"
_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"


def _predicates(table: str) -> tuple[str, str]:
    if table == "organizations":
        read = (
            f"id = {_ORG} OR id IN ("
            f"SELECT org_id FROM memberships WHERE user_id = {_USER})"
        )
        write = f"id = {_ORG}"
        return read, write
    if table == "memberships":
        return f"org_id = {_ORG} OR user_id = {_USER}", f"org_id = {_ORG}"
    return f"org_id = {_ORG}", f"org_id = {_ORG}"


def upgrade() -> None:
    for table in _TENANT_TABLES:
        read, write = _predicates(table)
        op.execute(f"DROP POLICY IF EXISTS {_POLICY} ON {table}")
        op.execute(
            f"CREATE POLICY {_POLICY} ON {table} FOR ALL TO PUBLIC "
            f"USING ({read}) WITH CHECK ({write})"
        )


def downgrade() -> None:
    # Recreate the 0003 variants (no NULLIF) on the two special tables.
    op.execute(f"DROP POLICY IF EXISTS {_POLICY} ON organizations")
    op.execute(
        f"CREATE POLICY {_POLICY} ON organizations FOR ALL TO PUBLIC "
        f"USING (id = current_setting('app.org_id', true)::uuid "
        f"OR id IN (SELECT org_id FROM memberships "
        f"WHERE user_id = current_setting('app.user_id', true)::uuid)) "
        f"WITH CHECK (id = current_setting('app.org_id', true)::uuid)"
    )
    op.execute(f"DROP POLICY IF EXISTS {_POLICY} ON memberships")
    op.execute(
        f"CREATE POLICY {_POLICY} ON memberships FOR ALL TO PUBLIC "
        f"USING (org_id = current_setting('app.org_id', true)::uuid "
        f"OR user_id = current_setting('app.user_id', true)::uuid) "
        f"WITH CHECK (org_id = current_setting('app.org_id', true)::uuid)"
    )
    for table in _TENANT_TABLES:
        if table in {"organizations", "memberships"}:
            continue
        predicate = f"org_id = current_setting('app.org_id', true)::uuid"
        op.execute(f"DROP POLICY IF EXISTS {_POLICY} ON {table}")
        op.execute(
            f"CREATE POLICY {_POLICY} ON {table} FOR ALL TO PUBLIC "
            f"USING ({predicate}) WITH CHECK ({predicate})"
        )

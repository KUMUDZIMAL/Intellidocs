"""App role and row level security.

Creates a non-superuser role (``Settings.app_db_user``) used by the API and
workers, grants data access, then enables FORCE RLS with a tenant policy on
every tenant table. Superusers and table owners bypass RLS, so the runtime must
never connect with ``Settings.database_url``.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-11 14:40:00.000000
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from alembic import op

from app.core.config import get_settings

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_IDENTIFIER = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")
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


def _quote_ident(name: str) -> str:
    if not _IDENTIFIER.match(name):
        raise ValueError(f"Unsafe SQL identifier: {name!r}")
    return f'"{name}"'


def _quote_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _tenant_column(table: str) -> str:
    return "id" if table == "organizations" else "org_id"


def upgrade() -> None:
    settings = get_settings()
    role = _quote_ident(settings.app_db_user)
    password = _quote_literal(settings.app_db_password)

    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = {_quote_literal(settings.app_db_user)}) THEN
                CREATE ROLE {role} LOGIN PASSWORD {password} NOSUPERUSER NOBYPASSRLS;
            ELSE
                ALTER ROLE {role} WITH LOGIN PASSWORD {password} NOSUPERUSER NOBYPASSRLS;
            END IF;
        END
        $$;
        """
    )
    op.execute(f"GRANT USAGE ON SCHEMA public TO {role}")
    op.execute(
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {role}"
    )
    op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {role}")

    for table in _TENANT_TABLES:
        table_sql = _quote_ident(table)
        column = _tenant_column(table)
        predicate = f"{column} = current_setting('app.org_id', true)::uuid"
        op.execute(f"ALTER TABLE {table_sql} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_sql} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {_POLICY} ON {table_sql} "
            f"FOR ALL TO PUBLIC USING ({predicate}) WITH CHECK ({predicate})"
        )


def downgrade() -> None:
    settings = get_settings()
    role = _quote_ident(settings.app_db_user)

    for table in _TENANT_TABLES:
        table_sql = _quote_ident(table)
        op.execute(f"DROP POLICY IF EXISTS {_POLICY} ON {table_sql}")
        op.execute(f"ALTER TABLE {table_sql} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_sql} DISABLE ROW LEVEL SECURITY")

    op.execute(f"REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM {role}")
    op.execute(f"REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM {role}")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {role}")
    op.execute(f"DROP ROLE IF EXISTS {role}")

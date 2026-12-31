"""Retrieval telemetry table, grants and RLS.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-11 18:20:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.config import get_settings

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_POLICY = "tenant_isolation"
_PREDICATE = "org_id = NULLIF(current_setting('app.org_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "retrieval_events",
        sa.Column("org_id", sa.UUID(), nullable=False),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("query", sa.String(length=1000), nullable=False),
        sa.Column("rewritten_query", sa.String(length=1000), server_default="", nullable=False),
        sa.Column("dense_hits", sa.Integer(), server_default="0", nullable=False),
        sa.Column("bm25_hits", sa.Integer(), server_default="0", nullable=False),
        sa.Column("result_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("reranked", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("latency_ms", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "top_chunk_ids",
            postgresql.ARRAY(sa.UUID()),
            server_default=sa.text("'{}'::uuid[]"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_retrieval_events_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_retrieval_events_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_retrieval_events_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retrieval_events")),
    )
    op.create_index(
        op.f("ix_retrieval_events_org_id"), "retrieval_events", ["org_id"], unique=False
    )
    op.create_index(
        op.f("ix_retrieval_events_workspace_id"),
        "retrieval_events",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "ix_retrieval_events_org_created",
        "retrieval_events",
        ["org_id", "created_at"],
        unique=False,
    )

    role = get_settings().app_db_user
    op.execute(
        f'GRANT SELECT, INSERT, UPDATE, DELETE ON retrieval_events TO "{role}"'
    )
    op.execute("ALTER TABLE retrieval_events ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE retrieval_events FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {_POLICY} ON retrieval_events FOR ALL TO PUBLIC "
        f"USING ({_PREDICATE}) WITH CHECK ({_PREDICATE})"
    )


def downgrade() -> None:
    op.execute(f"DROP POLICY IF EXISTS {_POLICY} ON retrieval_events")
    op.execute("ALTER TABLE retrieval_events DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_retrieval_events_org_created", table_name="retrieval_events")
    op.drop_index(op.f("ix_retrieval_events_workspace_id"), table_name="retrieval_events")
    op.drop_index(op.f("ix_retrieval_events_org_id"), table_name="retrieval_events")
    op.drop_table("retrieval_events")

"""Academic project workspaces and project-scoped intelligence outputs.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-29 18:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = ("comparisons", "extractions", "reports")


def upgrade() -> None:
    op.add_column("workspaces", sa.Column("description", sa.String(length=600), nullable=True))

    for table in _TABLES:
        op.add_column(
            table,
            sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True),
        )
        op.create_foreign_key(
            f"fk_{table}_workspace_id_workspaces",
            table,
            "workspaces",
            ["workspace_id"],
            ["id"],
            ondelete="CASCADE",
        )
        op.create_index(f"ix_{table}_workspace_created", table, ["workspace_id", "created_at"])

    op.execute(
        """
        UPDATE comparisons c
        SET workspace_id = picked.workspace_id
        FROM (
            SELECT DISTINCT ON (c2.id) c2.id AS comparison_id, d.workspace_id
            FROM comparisons c2
            JOIN LATERAL unnest(c2.document_ids) WITH ORDINALITY AS u(doc_id, ord) ON TRUE
            JOIN documents d ON d.id = u.doc_id
            WHERE c2.workspace_id IS NULL
            ORDER BY c2.id, u.ord
        ) picked
        WHERE c.id = picked.comparison_id AND c.workspace_id IS NULL
        """
    )
    op.execute(
        """
        UPDATE extractions e
        SET workspace_id = picked.workspace_id
        FROM (
            SELECT DISTINCT ON (e2.id) e2.id AS extraction_id, d.workspace_id
            FROM extractions e2
            JOIN LATERAL unnest(e2.document_ids) WITH ORDINALITY AS u(doc_id, ord) ON TRUE
            JOIN documents d ON d.id = u.doc_id
            WHERE e2.workspace_id IS NULL
            ORDER BY e2.id, u.ord
        ) picked
        WHERE e.id = picked.extraction_id AND e.workspace_id IS NULL
        """
    )
    op.execute(
        """
        UPDATE reports r
        SET workspace_id = c.workspace_id
        FROM comparisons c
        WHERE r.kind = 'comparison' AND r.source_id = c.id
          AND c.workspace_id IS NOT NULL AND r.workspace_id IS NULL
        """
    )
    op.execute(
        """
        UPDATE reports r
        SET workspace_id = e.workspace_id
        FROM extractions e
        WHERE r.kind = 'extraction' AND r.source_id = e.id
          AND e.workspace_id IS NOT NULL AND r.workspace_id IS NULL
        """
    )
    op.execute(
        """
        UPDATE reports r
        SET workspace_id = conv.workspace_id
        FROM messages m
        JOIN conversations conv ON conv.id = m.conversation_id
        WHERE r.kind = 'answer' AND r.source_id = m.id
          AND r.workspace_id IS NULL
        """
    )


def downgrade() -> None:
    for table in reversed(_TABLES):
        op.drop_index(f"ix_{table}_workspace_created", table_name=table)
        op.drop_constraint(f"fk_{table}_workspace_id_workspaces", table, type_="foreignkey")
        op.drop_column(table, "workspace_id")
    op.drop_column("workspaces", "description")

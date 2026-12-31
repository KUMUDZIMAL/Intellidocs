"""Allow ``pending_upload`` documents before the object is committed.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-11 16:05:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from app.db.enums import DocumentStatus, sql_values

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD = (
    "'queued', 'parsing', 'parsed', 'embedding', 'ready', 'failed'"
)


def upgrade() -> None:
    op.execute("ALTER TABLE documents DROP CONSTRAINT IF EXISTS ck_documents_status_valid")
    op.execute(
        "ALTER TABLE documents ADD CONSTRAINT ck_documents_status_valid "
        f"CHECK (status IN ({sql_values(DocumentStatus)}))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE documents DROP CONSTRAINT IF EXISTS ck_documents_status_valid")
    op.execute(
        "ALTER TABLE documents ADD CONSTRAINT ck_documents_status_valid "
        f"CHECK (status IN ({_OLD}))"
    )

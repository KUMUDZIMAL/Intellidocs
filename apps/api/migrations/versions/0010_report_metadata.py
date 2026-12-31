"""Report title and error message columns.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-12 21:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("reports", sa.Column("title", sa.String(length=300), nullable=True))
    op.add_column("reports", sa.Column("error", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("reports", "error")
    op.drop_column("reports", "title")

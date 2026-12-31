"""Read-path indexes for period filtering and recent-activity listings.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-12 22:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_INDEXES: tuple[tuple[str, str], ...] = (
    ("ix_usage_events_org_created", "usage_events"),
    ("ix_audit_logs_org_created", "audit_logs"),
    ("ix_reports_org_created", "reports"),
    ("ix_extractions_org_created", "extractions"),
    ("ix_comparisons_org_created", "comparisons"),
)


def upgrade() -> None:
    for name, table in _INDEXES:
        op.create_index(name, table, ["org_id", "created_at"], unique=False)


def downgrade() -> None:
    for name, table in reversed(_INDEXES):
        op.drop_index(name, table_name=table)

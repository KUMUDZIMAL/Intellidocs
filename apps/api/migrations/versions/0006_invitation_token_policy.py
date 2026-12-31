"""Allow invitation acceptance to resolve an invitation by its token hash.

The token is high-entropy (32 random bytes) and hashed at rest. The policy adds
``token_hash = current_setting('app.invite_token', true)`` so an unauthenticated
token holder can discover exactly one invitation, nothing else.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-11 16:10:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_POLICY = "tenant_isolation"


def upgrade() -> None:
    op.execute(f"DROP POLICY IF EXISTS {_POLICY} ON invitations")
    op.execute(
        f"CREATE POLICY {_POLICY} ON invitations FOR ALL TO PUBLIC "
        "USING (org_id = NULLIF(current_setting('app.org_id', true), '')::uuid "
        "OR token_hash = NULLIF(current_setting('app.invite_token', true), '')) "
        "WITH CHECK (org_id = NULLIF(current_setting('app.org_id', true), '')::uuid)"
    )


def downgrade() -> None:
    op.execute(f"DROP POLICY IF EXISTS {_POLICY} ON invitations")
    op.execute(
        f"CREATE POLICY {_POLICY} ON invitations FOR ALL TO PUBLIC "
        "USING (org_id = NULLIF(current_setting('app.org_id', true), '')::uuid) "
        "WITH CHECK (org_id = NULLIF(current_setting('app.org_id', true), '')::uuid)"
    )

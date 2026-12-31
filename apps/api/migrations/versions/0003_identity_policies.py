"""Identity-scoped policies for auth flows.

Login and ``/auth/me`` must resolve a user's own memberships and organizations
without already knowing a tenant. This migration widens the read predicate on
``memberships`` and ``organizations`` while keeping writes tenant-bound.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-11 15:10:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_POLICY = "tenant_isolation"
_ORG_READ = (
    "id = current_setting('app.org_id', true)::uuid "
    "OR id IN ("
    "SELECT org_id FROM memberships "
    "WHERE user_id = current_setting('app.user_id', true)::uuid"
    ")"
)
_TENANT_WRITE = "id = current_setting('app.org_id', true)::uuid"
_MEMBER_READ = (
    "org_id = current_setting('app.org_id', true)::uuid "
    "OR user_id = current_setting('app.user_id', true)::uuid"
)
_MEMBER_WRITE = "org_id = current_setting('app.org_id', true)::uuid"


def upgrade() -> None:
    op.execute(f"DROP POLICY IF EXISTS {_POLICY} ON organizations")
    op.execute(
        f"CREATE POLICY {_POLICY} ON organizations FOR ALL TO PUBLIC "
        f"USING ({_ORG_READ}) WITH CHECK ({_TENANT_WRITE})"
    )
    op.execute(f"DROP POLICY IF EXISTS {_POLICY} ON memberships")
    op.execute(
        f"CREATE POLICY {_POLICY} ON memberships FOR ALL TO PUBLIC "
        f"USING ({_MEMBER_READ}) WITH CHECK ({_MEMBER_WRITE})"
    )


def downgrade() -> None:
    op.execute(f"DROP POLICY IF EXISTS {_POLICY} ON memberships")
    op.execute(
        f"CREATE POLICY {_POLICY} ON memberships FOR ALL TO PUBLIC "
        f"USING ({_MEMBER_WRITE}) WITH CHECK ({_MEMBER_WRITE})"
    )
    op.execute(f"DROP POLICY IF EXISTS {_POLICY} ON organizations")
    op.execute(
        f"CREATE POLICY {_POLICY} ON organizations FOR ALL TO PUBLIC "
        f"USING ({_TENANT_WRITE}) WITH CHECK ({_TENANT_WRITE})"
    )

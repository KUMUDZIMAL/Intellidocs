"""Tenant context propagation to PostgreSQL RLS policies.

The app role is not a superuser, so every tenant query is filtered by the
``tenant_isolation`` policy, which reads ``app.org_id``. Use ``set_tenant`` at
the start of any transaction that touches tenant tables.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

TENANT_SETTING = "app.org_id"
USER_SETTING = "app.user_id"
INVITE_SETTING = "app.invite_token"


class TenantContextError(RuntimeError):
    """Raised when tenant-scoped work runs without a tenant."""


async def set_tenant(session: AsyncSession, org_id: uuid.UUID) -> None:
    """Bind ``app.org_id`` for the current transaction (``is_local=true``)."""
    await session.execute(
        text("SELECT set_config(:setting, :value, true)"),
        {"setting": TENANT_SETTING, "value": str(org_id)},
    )


@asynccontextmanager
async def tenant_transaction(
    session: AsyncSession, org_id: uuid.UUID
) -> AsyncIterator[AsyncSession]:
    """Run one RLS-scoped transaction, committing on success.

    ``set_config(..., is_local=true)`` is transaction-scoped, so the tenant must
    be re-bound for every transaction. Always use this helper (or call
    ``set_tenant`` yourself) after a commit.
    """
    await set_tenant(session, org_id)
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise


async def set_user_context(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Bind ``app.user_id`` so a user can resolve their own memberships/orgs."""
    await session.execute(
        text("SELECT set_config(:setting, :value, true)"),
        {"setting": USER_SETTING, "value": str(user_id)},
    )


@asynccontextmanager
async def user_transaction(
    session: AsyncSession, *, user_id: uuid.UUID, org_id: uuid.UUID | None = None
) -> AsyncIterator[AsyncSession]:
    """Identity-scoped transaction: own memberships readable, tenant optional."""
    await set_user_context(session, user_id)
    if org_id is not None:
        await set_tenant(session, org_id)
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise


async def set_invite_token(session: AsyncSession, token_hash: str) -> None:
    """Allow resolving a single invitation by its hashed token."""
    await session.execute(
        text("SELECT set_config(:setting, :value, true)"),
        {"setting": INVITE_SETTING, "value": token_hash},
    )


async def current_tenant(session: AsyncSession) -> uuid.UUID | None:
    """Read the tenant bound to the current transaction, if any."""
    result = await session.execute(
        text("SELECT current_setting(:setting, true)"),
        {"setting": TENANT_SETTING},
    )
    value = result.scalar_one_or_none()
    if not value:
        return None
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None


def require_tenant(org_id: uuid.UUID | None) -> uuid.UUID:
    if org_id is None:
        raise TenantContextError("A tenant (org_id) is required for this operation")
    return org_id

"""Subscription, plan changes and audit log queries."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.audit import record_audit
from app.auth.deps import Principal
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models.organization import Organization
from app.db.models.usage import AuditLog, Subscription
from app.db.tenant import tenant_transaction
from app.schemas.billing import PlanChangeRequest, SubscriptionRead, UsageSummary
from app.services.usage import (
    PLAN_LIMITS,
    get_effective_limits,
    usage_snapshot,
)


def _require_org(principal: Principal, org_id: uuid.UUID) -> None:
    if principal.org_id != org_id:
        raise AppError(status_code=404, title="Organization not found", code="not_found")


async def get_usage(
    session: AsyncSession,
    principal: Principal,
    org_id: uuid.UUID,
    period: str | None = None,
) -> UsageSummary:
    _require_org(principal, org_id)
    data = await usage_snapshot(session, org_id, period)
    return UsageSummary(**data)


async def get_subscription(
    session: AsyncSession, principal: Principal, org_id: uuid.UUID
) -> SubscriptionRead:
    _require_org(principal, org_id)
    settings = get_settings()
    async with tenant_transaction(session, org_id):
        subscription = await session.scalar(
            select(Subscription).where(Subscription.org_id == org_id)
        )
        plan, limits = await get_effective_limits(session, org_id)
    return SubscriptionRead(
        plan=plan,
        status=subscription.status if subscription is not None else "active",
        limits=limits,
        current_period_end=subscription.current_period_end if subscription is not None else None,
        can_change_plan=settings.billing_allow_plan_change,
    )


async def change_plan(
    session: AsyncSession,
    principal: Principal,
    org_id: uuid.UUID,
    payload: PlanChangeRequest,
) -> SubscriptionRead:
    """Development-safe plan switch. Production billing goes through Stripe."""
    _require_org(principal, org_id)
    settings = get_settings()
    if not settings.billing_allow_plan_change:
        raise AppError(
            status_code=403,
            title="Plan changes are disabled",
            detail="Manage the subscription through the billing provider",
            code="plan_change_disabled",
        )
    plan = payload.plan
    async with tenant_transaction(session, org_id):
        organization = await session.get(Organization, org_id)
        if organization is None:
            raise AppError(status_code=404, title="Organization not found", code="not_found")
        previous = organization.plan or "free"
        organization.plan = plan
        subscription = await session.scalar(
            select(Subscription).where(Subscription.org_id == org_id)
        )
        if subscription is None:
            subscription = Subscription(org_id=org_id, plan=plan)
            session.add(subscription)
        subscription.plan = plan
        subscription.status = "active"
        subscription.limits = dict(PLAN_LIMITS[plan])
        await record_audit(
            session,
            org_id=org_id,
            actor_id=principal.user_id,
            action="billing.plan_changed",
            target_type="organization",
            target_id=str(org_id),
            meta={"from": previous, "to": plan},
        )
        limits = dict(subscription.limits)
        status = subscription.status
        period_end = subscription.current_period_end
    return SubscriptionRead(
        plan=plan,
        status=status or "active",
        limits=limits,
        current_period_end=period_end,
        can_change_plan=True,
    )


async def list_audit_logs(
    session: AsyncSession, principal: Principal, org_id: uuid.UUID, limit: int = 50
) -> list[AuditLog]:
    _require_org(principal, org_id)
    async with tenant_transaction(session, org_id):
        return list(
            (
                await session.scalars(
                    select(AuditLog)
                    .where(AuditLog.org_id == org_id)
                    .order_by(AuditLog.created_at.desc())
                    .limit(min(limit, 200))
                )
            ).all()
        )

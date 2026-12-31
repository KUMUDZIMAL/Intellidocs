"""Usage, subscription, plan change and audit log routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import PrincipalDep, csrf_protect, require_roles
from app.core.deps import get_session
from app.db.enums import OrgRole
from app.schemas.billing import (
    AuditLogRead,
    PlanChangeRequest,
    SubscriptionRead,
    UsageSummary,
)
from app.services import billing as billing_service

router = APIRouter(tags=["billing"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
ADMIN_ROLES = (OrgRole.OWNER, OrgRole.ADMIN)


@router.get("/organizations/{org_id}/usage", response_model=UsageSummary)
async def get_usage(
    org_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
    period: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
) -> UsageSummary:
    return await billing_service.get_usage(session, principal, org_id, period)


@router.get("/organizations/{org_id}/subscription", response_model=SubscriptionRead)
async def get_subscription(
    org_id: uuid.UUID, principal: PrincipalDep, session: SessionDep
) -> SubscriptionRead:
    return await billing_service.get_subscription(session, principal, org_id)


@router.post(
    "/organizations/{org_id}/subscription/plan",
    response_model=SubscriptionRead,
    dependencies=[Depends(csrf_protect)],
    summary="Switch plan (owner only; development flow until Stripe checkout)",
)
async def change_plan(
    org_id: uuid.UUID,
    body: PlanChangeRequest,
    principal: PrincipalDep,
    session: SessionDep,
) -> SubscriptionRead:
    require_roles(principal, OrgRole.OWNER)
    return await billing_service.change_plan(session, principal, org_id, body)


@router.get(
    "/organizations/{org_id}/audit-logs",
    response_model=list[AuditLogRead],
    summary="Recent audit trail (owner/admin)",
)
async def list_audit_logs(
    org_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[AuditLogRead]:
    require_roles(principal, *ADMIN_ROLES)
    rows = await billing_service.list_audit_logs(session, principal, org_id, limit)
    return [AuditLogRead.model_validate(row) for row in rows]

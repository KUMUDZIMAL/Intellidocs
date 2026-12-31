"""Retrieval analytics route."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import PrincipalDep, require_roles
from app.core.deps import get_session
from app.db.enums import OrgRole
from app.schemas.analytics import RetrievalStats
from app.services.analytics import retrieval_stats

router = APIRouter(tags=["analytics"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]

ADMIN_ROLES = (OrgRole.OWNER, OrgRole.ADMIN)


@router.get(
    "/organizations/{org_id}/retrieval/stats",
    response_model=RetrievalStats,
    summary="Aggregate retrieval telemetry (owner/admin)",
)
async def get_retrieval_stats(
    org_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
    days: int = Query(default=7, ge=1, le=90),
) -> RetrievalStats:
    require_roles(principal, *ADMIN_ROLES)
    return await retrieval_stats(session, principal, org_id, days)

"""Dashboard overview route."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import PrincipalDep
from app.core.deps import get_session
from app.schemas.dashboard import DashboardResponse
from app.services.dashboard import dashboard_overview

router = APIRouter(tags=["dashboard"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.get(
    "/dashboard",
    response_model=DashboardResponse,
    summary="Recent projects, documents, conversations, comparisons and reports",
)
async def get_dashboard(principal: PrincipalDep, session: SessionDep) -> DashboardResponse:
    return await dashboard_overview(session, principal)

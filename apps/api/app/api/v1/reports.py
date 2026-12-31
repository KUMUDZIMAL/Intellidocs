"""Report routes: request, list, detail and presigned download."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import PrincipalDep, csrf_protect
from app.core.config import get_settings
from app.core.deps import get_session
from app.core.rate_limit import enforce_rate_limit
from app.schemas.reports import ReportCreate, ReportDownload, ReportRead
from app.services import reports as report_service

router = APIRouter(tags=["reports"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.post(
    "/reports",
    response_model=ReportRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(csrf_protect)],
    summary="Queue a branded PDF report from an answer, comparison or extraction",
)
async def create_report(
    body: ReportCreate,
    principal: PrincipalDep,
    session: SessionDep,
) -> ReportRead:
    await enforce_rate_limit(
        bucket="reports",
        identifier=f"{principal.org_id}:{principal.user_id}",
        limit=get_settings().report_rate_limit_per_min,
        window_seconds=60,
    )
    report = await report_service.create_report(session, principal, body)
    return ReportRead.model_validate(report)


@router.get("/reports", response_model=list[ReportRead])
async def list_reports(
    principal: PrincipalDep,
    session: SessionDep,
    workspace_id: uuid.UUID | None = Query(default=None),
) -> list[ReportRead]:
    rows = await report_service.list_reports(session, principal, workspace_id)
    return [ReportRead.model_validate(row) for row in rows]


@router.get("/reports/{report_id}", response_model=ReportRead)
async def get_report(
    report_id: uuid.UUID, principal: PrincipalDep, session: SessionDep
) -> ReportRead:
    report = await report_service.get_report(session, principal, report_id)
    return ReportRead.model_validate(report)


@router.get(
    "/reports/{report_id}/download",
    response_model=ReportDownload,
    summary="Short-lived presigned URL for a finished report",
)
async def download_report(
    report_id: uuid.UUID, principal: PrincipalDep, session: SessionDep
) -> ReportDownload:
    return await report_service.report_download(session, principal, report_id)

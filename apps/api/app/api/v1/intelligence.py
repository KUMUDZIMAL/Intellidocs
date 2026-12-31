"""Extraction and comparison routes, plus export."""

from __future__ import annotations

import csv
import io
import json
import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from openpyxl import Workbook
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import PrincipalDep, csrf_protect
from app.core.config import get_settings
from app.core.deps import get_session
from app.core.errors import AppError
from app.core.rate_limit import enforce_rate_limit
from app.schemas.intelligence import (
    ComparisonCreate,
    ComparisonRead,
    ExtractionCreate,
    ExtractionRead,
)
from app.services import intelligence as service

router = APIRouter(tags=["intelligence"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
_SLUG = re.compile(r"[^a-z0-9]+")


def _filename(name: str, suffix: str) -> str:
    slug = _SLUG.sub("-", name.lower()).strip("-")[:60] or "extraction"
    return f"{slug}.{suffix}"


@router.post(
    "/workspaces/{workspace_id}/extractions",
    response_model=ExtractionRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(csrf_protect)],
    summary="Queue a schema-driven extraction",
)
async def create_extraction(
    workspace_id: uuid.UUID,
    body: ExtractionCreate,
    principal: PrincipalDep,
    session: SessionDep,
) -> ExtractionRead:
    await enforce_rate_limit(
        bucket="intelligence",
        identifier=f"{principal.org_id}:{principal.user_id}",
        limit=get_settings().intelligence_rate_limit_per_min,
        window_seconds=60,
    )
    extraction = await service.create_extraction(session, principal, body, workspace_id)
    return ExtractionRead.model_validate(extraction)


@router.get("/extractions", response_model=list[ExtractionRead])
async def list_extractions(
    principal: PrincipalDep,
    session: SessionDep,
    workspace_id: uuid.UUID | None = Query(default=None),
) -> list[ExtractionRead]:
    rows = await service.list_extractions(session, principal, workspace_id)
    return [ExtractionRead.model_validate(row) for row in rows]


@router.get("/extractions/{extraction_id}", response_model=ExtractionRead)
async def get_extraction(
    extraction_id: uuid.UUID, principal: PrincipalDep, session: SessionDep
) -> ExtractionRead:
    extraction = await service.get_extraction(session, principal, extraction_id)
    return ExtractionRead.model_validate(extraction)


@router.get(
    "/extractions/{extraction_id}/export",
    summary="Export an extraction as CSV, XLSX or raw JSON",
)
async def export_extraction(
    extraction_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
    export_format: str = Query(default="csv", alias="format", pattern="^(csv|xlsx|json)$"),
) -> Response:
    extraction = await service.get_extraction(session, principal, extraction_id)
    if extraction.result is None:
        raise AppError(
            status_code=409,
            title="Extraction not finished",
            detail="Wait for the job to complete before exporting",
            code="not_ready",
        )

    json_name = _filename(extraction.name, "json")
    csv_name = _filename(extraction.name, "csv")
    xlsx_name = _filename(extraction.name, "xlsx")
    if export_format == "json":
        return Response(
            content=json.dumps(extraction.result, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{json_name}"'},
        )

    headers, rows = service.extraction_table(extraction.result)
    if export_format == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(headers)
        writer.writerows(rows)
        return Response(
            content=buffer.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{csv_name}"'},
        )

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Extraction"
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    output = io.BytesIO()
    workbook.save(output)
    return Response(
        content=output.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{xlsx_name}"'},
    )


@router.post(
    "/workspaces/{workspace_id}/comparisons",
    response_model=ComparisonRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(csrf_protect)],
    summary="Queue a multi-document comparison",
)
async def create_comparison(
    workspace_id: uuid.UUID,
    body: ComparisonCreate,
    principal: PrincipalDep,
    session: SessionDep,
) -> ComparisonRead:
    await enforce_rate_limit(
        bucket="intelligence",
        identifier=f"{principal.org_id}:{principal.user_id}",
        limit=get_settings().intelligence_rate_limit_per_min,
        window_seconds=60,
    )
    comparison = await service.create_comparison(session, principal, body, workspace_id)
    return ComparisonRead.model_validate(comparison)


@router.get("/comparisons", response_model=list[ComparisonRead])
async def list_comparisons(
    principal: PrincipalDep,
    session: SessionDep,
    workspace_id: uuid.UUID | None = Query(default=None),
) -> list[ComparisonRead]:
    rows = await service.list_comparisons(session, principal, workspace_id)
    return [ComparisonRead.model_validate(row) for row in rows]


@router.get("/comparisons/{comparison_id}", response_model=ComparisonRead)
async def get_comparison(
    comparison_id: uuid.UUID, principal: PrincipalDep, session: SessionDep
) -> ComparisonRead:
    comparison = await service.get_comparison(session, principal, comparison_id)
    return ComparisonRead.model_validate(comparison)

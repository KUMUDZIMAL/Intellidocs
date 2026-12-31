"""Hybrid search route."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import PrincipalDep, csrf_protect
from app.core.config import get_settings
from app.core.deps import get_session
from app.core.rate_limit import enforce_rate_limit
from app.schemas.search import SearchHistoryItem, SearchRequest, SearchResponse
from app.services.search import hybrid_search, list_search_history

router = APIRouter(tags=["search"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.post(
    "/workspaces/{workspace_id}/search",
    response_model=SearchResponse,
    dependencies=[Depends(csrf_protect)],
    summary="Hybrid retrieval (dense + BM25 + RRF + optional rerank)",
)
async def search_workspace(
    workspace_id: uuid.UUID,
    body: SearchRequest,
    principal: PrincipalDep,
    session: SessionDep,
) -> SearchResponse:
    await enforce_rate_limit(
        bucket="search",
        identifier=f"{principal.org_id}:{principal.user_id}",
        limit=get_settings().search_rate_limit_per_min,
        window_seconds=60,
    )
    return await hybrid_search(session, principal, workspace_id, body)


@router.get(
    "/workspaces/{workspace_id}/search/history",
    response_model=list[SearchHistoryItem],
    summary="Recent searches run in this project",
)
async def search_history(
    workspace_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
    limit: int = Query(default=20, ge=1, le=50),
) -> list[SearchHistoryItem]:
    rows = await list_search_history(session, principal, workspace_id, limit)
    return [SearchHistoryItem.model_validate(row) for row in rows]

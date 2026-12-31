"""API v1 metadata route."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.health import MetaResponse

router = APIRouter(tags=["meta"])


@router.get("/meta", response_model=MetaResponse, summary="API metadata")
async def meta(settings: Annotated[Settings, Depends(get_settings)]) -> MetaResponse:
    return MetaResponse(
        name=settings.app_name,
        version=settings.version,
        environment=settings.env,
        api_prefix=settings.api_prefix,
    )

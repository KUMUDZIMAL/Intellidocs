"""Health probe route."""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.schemas.health import HealthResponse
from app.services.health import NOT_CONFIGURED, OK, probe_database, probe_redis

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Liveness and readiness probe")
async def health(
    settings: Annotated[Settings, Depends(get_settings)],
    response: Response,
) -> HealthResponse:
    """Probe Postgres and Redis.

    * ``ok``       — database reachable.
    * ``degraded`` — database reachable, Redis down (caching/queues impaired).
    * ``error``    — database unreachable (HTTP 503).
    """
    database, redis = await asyncio.gather(probe_database(settings), probe_redis(settings))

    if database != OK:
        overall = "error"
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    elif redis != OK:
        overall = "degraded"
    else:
        overall = "ok"

    return HealthResponse(
        status=overall,
        version=settings.version,
        env=settings.env,
        dependencies={
            "database": database,
            "redis": redis,
            "object_storage": NOT_CONFIGURED,
            "vector_store": NOT_CONFIGURED,
        },
    )

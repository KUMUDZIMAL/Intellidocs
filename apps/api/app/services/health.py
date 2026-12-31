"""Dependency probes for the health endpoint."""

from __future__ import annotations

import asyncio

import redis.asyncio as aioredis
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.db.session import get_engine

OK = "ok"
ERROR = "error"
NOT_CONFIGURED = "not_configured"


async def probe_database(settings: Settings | None = None) -> str:
    """Run ``SELECT 1`` through the app role with a hard timeout."""
    settings = settings or get_settings()
    try:
        async with asyncio.timeout(settings.db_probe_timeout):
            engine = get_engine(settings)
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        return OK
    except Exception:
        return ERROR


async def probe_redis(settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    client = aioredis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2)
    try:
        async with asyncio.timeout(2.0):
            await client.ping()
        return OK
    except Exception:
        return ERROR
    finally:
        await client.aclose()  # type: ignore[attr-defined]

"""Shared async Redis client (cache, sessions, rate limits)."""

from __future__ import annotations

from typing import Any

import redis.asyncio as aioredis

from app.core.config import get_settings

_client: Any = None


def get_redis() -> Any:
    global _client
    if _client is None:
        settings = get_settings()
        _client = aioredis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
    return _client


async def close_redis() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
    _client = None

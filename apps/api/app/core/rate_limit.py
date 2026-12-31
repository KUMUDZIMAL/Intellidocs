"""Generic Redis sliding-window rate limiter for API endpoints."""

from __future__ import annotations

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.redis import get_redis


async def enforce_rate_limit(
    *, bucket: str, identifier: str, limit: int, window_seconds: int
) -> None:
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return

    redis = get_redis()
    key = f"rate:{bucket}:{identifier}"
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, window_seconds)
    if count > limit:
        ttl = await redis.ttl(key)
        raise AppError(
            status_code=429,
            title="Too many requests",
            detail=f"Retry in {max(ttl, 1)} seconds",
            code="rate_limited",
        )

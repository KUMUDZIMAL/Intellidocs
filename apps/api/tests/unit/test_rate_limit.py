"""Unit tests for the generic rate limiter."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from app.core import rate_limit
from app.core.errors import AppError

pytestmark = pytest.mark.asyncio(loop_scope="session")


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, int] = {}
        self.expires: dict[str, int] = {}

    async def incr(self, key: str) -> int:
        self.values[key] = self.values.get(key, 0) + 1
        return self.values[key]

    async def expire(self, key: str, seconds: int) -> bool:
        self.expires[key] = seconds
        return True

    async def ttl(self, key: str) -> int:
        return 42


async def test_limit_exceeded_raises_429(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    fake = FakeRedis()
    monkeypatch.setattr(
        rate_limit, "get_settings", lambda: SimpleNamespace(rate_limit_enabled=True)
    )
    monkeypatch.setattr(rate_limit, "get_redis", lambda: fake)

    await rate_limit.enforce_rate_limit(
        bucket="search", identifier="org:user", limit=2, window_seconds=60
    )
    await rate_limit.enforce_rate_limit(
        bucket="search", identifier="org:user", limit=2, window_seconds=60
    )
    with pytest.raises(AppError) as excinfo:
        await rate_limit.enforce_rate_limit(
            bucket="search", identifier="org:user", limit=2, window_seconds=60
        )

    assert excinfo.value.status_code == 429
    assert excinfo.value.code == "rate_limited"
    assert fake.expires["rate:search:org:user"] == 60


async def test_disabled_limiter_is_a_noop(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(
        rate_limit, "get_settings", lambda: SimpleNamespace(rate_limit_enabled=False)
    )

    def explode() -> None:
        raise AssertionError("redis should not be called")

    monkeypatch.setattr(rate_limit, "get_redis", explode)
    await rate_limit.enforce_rate_limit(
        bucket="search", identifier="org:user", limit=1, window_seconds=60
    )

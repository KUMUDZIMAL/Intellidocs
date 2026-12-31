"""Redis-backed refresh-session store and single-use purpose tokens."""

from __future__ import annotations

import json
import uuid
from typing import Any

from app.core.redis import get_redis

REFRESH_PREFIX = "auth:refresh:"
USER_SESSIONS_PREFIX = "auth:user_sessions:"
PURPOSE_PREFIX = "auth:purpose:"


def _refresh_key(session_id: str) -> str:
    return f"{REFRESH_PREFIX}{session_id}"


def _user_sessions_key(user_id: uuid.UUID | str) -> str:
    return f"{USER_SESSIONS_PREFIX}{user_id}"


async def save_session(*, session_id: str, record: str, user_id: uuid.UUID, ttl: int) -> None:
    redis = get_redis()
    async with redis.pipeline(transaction=False) as pipe:
        pipe.set(_refresh_key(session_id), record, ex=ttl)
        pipe.sadd(_user_sessions_key(user_id), session_id)
        pipe.expire(_user_sessions_key(user_id), ttl)
        await pipe.execute()


async def load_session(session_id: str) -> dict[str, Any] | None:
    raw = await get_redis().get(_refresh_key(session_id))
    if raw is None:
        return None
    data: dict[str, Any] = json.loads(raw)
    return data


async def session_is_active(session_id: str) -> bool:
    return bool(await get_redis().exists(_refresh_key(session_id)))


async def revoke_session(*, session_id: str, user_id: uuid.UUID | None = None) -> None:
    redis = get_redis()
    async with redis.pipeline(transaction=False) as pipe:
        pipe.delete(_refresh_key(session_id))
        if user_id is not None:
            pipe.srem(_user_sessions_key(user_id), session_id)
        await pipe.execute()


async def revoke_all_sessions(user_id: uuid.UUID) -> None:
    redis = get_redis()
    key = _user_sessions_key(user_id)
    session_ids = await redis.smembers(key)
    async with redis.pipeline(transaction=False) as pipe:
        for session_id in session_ids:
            pipe.delete(_refresh_key(session_id))
        pipe.delete(key)
        await pipe.execute()


async def consume_purpose_token(*, purpose: str, token_id: str, ttl: int) -> bool:
    """Mark a purpose token as used. Returns False if it was already consumed."""
    key = f"{PURPOSE_PREFIX}{purpose}:{token_id}"
    created = await get_redis().set(key, "1", ex=ttl, nx=True)
    return bool(created)

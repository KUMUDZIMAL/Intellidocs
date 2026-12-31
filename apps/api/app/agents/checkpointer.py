"""LangGraph checkpointer: Postgres when available, in-memory otherwise."""

from __future__ import annotations

import sys
from typing import Any

import structlog
from app.core.config import Settings, get_settings
from langgraph.checkpoint.memory import MemorySaver

logger = structlog.get_logger(__name__)

_saver: Any = None


async def get_checkpointer(settings: Settings | None = None) -> Any:
    global _saver
    if _saver is not None:
        return _saver
    settings = settings or get_settings()
    if not settings.chat_checkpointer:
        _saver = MemorySaver()
        return _saver

    if sys.platform == "win32":
        # psycopg async pools cannot use the Windows ProactorEventLoop. Docker
        # and Linux deployments use the Postgres saver; local Windows uses memory.
        logger.info("chat_checkpointer_windows_memory")
        _saver = MemorySaver()
        return _saver

    try:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
        from psycopg_pool import AsyncConnectionPool

        conninfo = settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
        pool = AsyncConnectionPool(
            conninfo=conninfo,
            max_size=5,
            open=False,
            kwargs={"autocommit": True, "prepare_threshold": 0},
        )
        await pool.open()
        saver = AsyncPostgresSaver(pool)
        await saver.setup()
        _saver = saver
        logger.info("chat_checkpointer_postgres")
    except Exception as exc:
        logger.warning("chat_checkpointer_fallback", error=str(exc)[:200])
        _saver = MemorySaver()
    return _saver

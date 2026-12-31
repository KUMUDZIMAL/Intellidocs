"""Shared fixtures for database-backed tests.

Integration tests run against the Docker Compose PostgreSQL instance. Provide:

    TEST_DATABASE_URL=postgresql+asyncpg://intellidocs:intellidocs@localhost:55432/intellidocs_test
    TEST_APP_DATABASE_URL=postgresql+asyncpg://intellidocs_app:intellidocs_app@localhost:55432/intellidocs_test

Use a dedicated test database (``intellidocs_test``): these fixtures truncate
``organizations``/``users`` CASCADE, which would wipe a development database.
Tests that need the database skip cleanly when these are absent.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

# Must happen before ``app.main`` is imported by test modules.
os.environ.setdefault("AUTH_RATE_LIMIT_ENABLED", "false")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
os.environ.setdefault("REDIS_URL", os.getenv("REDIS_URL", "redis://localhost:6379/0"))
if os.getenv("TEST_APP_DATABASE_URL"):
    os.environ.setdefault("APP_DATABASE_URL", os.environ["TEST_APP_DATABASE_URL"])
os.environ.setdefault("S3_ENDPOINT_URL", "http://localhost:9090")
os.environ.setdefault("S3_PUBLIC_ENDPOINT_URL", "http://localhost:9090")
os.environ.setdefault("S3_BUCKET", "intellidocs-dev")
os.environ.setdefault("S3_FORCE_PATH_STYLE", "true")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "intellidocs")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "intellidocs-secret")
os.environ.setdefault("AWS_REGION", "us-east-1")
os.environ.setdefault("RAG_REWRITE_ENABLED", "false")
os.environ.setdefault("RERANK_ENABLED", "false")
os.environ.setdefault("CHAT_CHECKPOINTER", "false")

API_ROOT = Path(__file__).resolve().parents[1]
OWNER_URL = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
APP_URL = os.getenv("TEST_APP_DATABASE_URL")
requires_db = pytest.mark.skipif(
    not (OWNER_URL and APP_URL),
    reason="TEST_DATABASE_URL and TEST_APP_DATABASE_URL are not set",
)


@pytest.fixture(scope="session")
def migrated_database() -> None:
    """Apply migrations once per test session (owner connection)."""
    assert OWNER_URL is not None
    env = {
        **os.environ,
        "DATABASE_URL": OWNER_URL,
        "APP_DB_USER": os.getenv("APP_DB_USER", "intellidocs_app"),
        "APP_DB_PASSWORD": os.getenv("APP_DB_PASSWORD", "intellidocs_app"),
    }
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.skip(f"alembic upgrade failed: {result.stderr[-500:]}")


@pytest.fixture(scope="session")
def storage_ready() -> None:
    from app.services.storage import ensure_bucket

    try:
        ensure_bucket()
    except Exception as exc:
        pytest.skip(f"object storage unavailable: {exc}")


@pytest_asyncio.fixture(loop_scope="session")
async def owner_engine(migrated_database: None) -> AsyncIterator[AsyncEngine]:
    assert OWNER_URL is not None
    engine = create_async_engine(OWNER_URL, poolclass=NullPool)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture(loop_scope="session")
async def app_engine(migrated_database: None) -> AsyncIterator[AsyncEngine]:
    assert APP_URL is not None
    engine = create_async_engine(APP_URL, poolclass=NullPool)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture(loop_scope="session")
async def owner_session(owner_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    factory = async_sessionmaker(owner_engine, expire_on_commit=False)
    async with factory() as session:
        await session.execute(text("TRUNCATE organizations, users RESTART IDENTITY CASCADE"))
        await session.commit()
        try:
            yield session
        finally:
            await session.rollback()
            await session.execute(text("TRUNCATE organizations, users RESTART IDENTITY CASCADE"))
            await session.commit()


@pytest_asyncio.fixture(scope="session", loop_scope="session", autouse=True)
async def _close_app_resources() -> AsyncIterator[None]:
    yield
    from app.core.redis import close_redis
    from app.db.session import dispose_engine

    await close_redis()
    await dispose_engine()


@pytest.fixture(autouse=True)
def _disable_task_enqueue(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests from publishing real Celery jobs to Redis."""
    monkeypatch.setattr("app.services.documents.enqueue_ingest", lambda **_kwargs: None)
    monkeypatch.setattr("app.services.ingest.enqueue_embed", lambda **_kwargs: None)
    monkeypatch.setattr("app.services.intelligence.enqueue_extraction", lambda **_kwargs: None)
    monkeypatch.setattr("app.services.intelligence.enqueue_comparison", lambda **_kwargs: None)
    monkeypatch.setattr("app.services.reports.enqueue_report", lambda **_kwargs: None)
    monkeypatch.setattr("app.services.documents.enqueue_purge_document", lambda **_kwargs: None)

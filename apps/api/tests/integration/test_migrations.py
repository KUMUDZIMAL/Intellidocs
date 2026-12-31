"""Migration smoke tests against a live database."""

from __future__ import annotations

import os

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.db.models import GLOBAL_TABLES, TENANT_TABLES
from sqlalchemy import text
from tests.conftest import API_ROOT

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]


async def test_head_revision_and_table_count(owner_session) -> None:  # type: ignore[no-untyped-def]
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
    head = ScriptDirectory.from_config(cfg).get_current_head()
    revision = await owner_session.scalar(text("SELECT version_num FROM alembic_version"))
    assert revision == head

    tables = await owner_session.scalars(
        text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    )
    created = {name for name in tables if name != "alembic_version"}
    expected = len(set(TENANT_TABLES) | set(GLOBAL_TABLES))
    assert len(created) == expected
    assert {"organizations", "documents", "chunks", "usage_counters", "retrieval_events"} <= created


async def test_rls_is_enabled_and_forced(owner_session) -> None:  # type: ignore[no-untyped-def]
    rows = await owner_session.execute(
        text(
            """
            SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relkind = 'r'
              AND c.relname IN ('organizations', 'documents', 'chunks')
            """
        )
    )
    flags = {row.relname: (row.relrowsecurity, row.relforcerowsecurity) for row in rows}
    assert flags["organizations"] == (True, True)
    assert flags["documents"] == (True, True)
    assert flags["chunks"] == (True, True)


async def test_app_role_is_not_superuser(owner_session) -> None:  # type: ignore[no-untyped-def]
    role = os.getenv("APP_DB_USER", "intellidocs_app")
    row = await owner_session.execute(
        text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = :role").bindparams(
            role=role
        )
    )
    result = row.one()
    assert result.rolsuper is False
    assert result.rolbypassrls is False

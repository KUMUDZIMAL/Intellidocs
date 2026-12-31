"""Tenant isolation invariants: every tenant table has forced RLS + policy."""

from __future__ import annotations

import pytest
from app.db.models import GLOBAL_TABLES, TENANT_TABLES
from sqlalchemy import text

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]


async def test_every_tenant_table_has_forced_rls_and_policy(owner_session) -> None:  # type: ignore[no-untyped-def]
    rows = await owner_session.execute(
        text(
            """
            SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relkind = 'r'
            """
        )
    )
    flags = {row.relname: (row.relrowsecurity, row.relforcerowsecurity) for row in rows}
    missing = [
        f"{table}={flags.get(table)}" for table in TENANT_TABLES if flags.get(table) != (True, True)
    ]
    assert not missing, f"RLS not forced on: {missing}"

    for table in GLOBAL_TABLES:
        assert table in flags, f"global table {table} missing"

    policy_rows = await owner_session.execute(
        text(
            "SELECT tablename FROM pg_policies "
            "WHERE schemaname = 'public' AND policyname = 'tenant_isolation'"
        )
    )
    policied = {row.tablename for row in policy_rows}
    without_policy = [table for table in TENANT_TABLES if table not in policied]
    assert not without_policy, f"tenant_isolation policy missing on: {without_policy}"

"""Tenant isolation: repository scoping and PostgreSQL RLS."""

from __future__ import annotations

import uuid

import pytest
from app.db.tenant import set_tenant
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]


async def _seed_two_orgs(owner_session) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:  # type: ignore[no-untyped-def]
    org_a, org_b = uuid.uuid4(), uuid.uuid4()
    workspace_a = uuid.uuid4()
    await owner_session.execute(
        text(
            "INSERT INTO organizations (id, name, slug) "
            "VALUES (:a, 'Org A', 'org-a'), (:b, 'Org B', 'org-b')"
        ),
        {"a": org_a, "b": org_b},
    )
    await owner_session.execute(
        text("INSERT INTO workspaces (id, org_id, name) VALUES (:id, :org, 'Main')"),
        {"id": workspace_a, "org": org_a},
    )
    await owner_session.execute(
        text("INSERT INTO workspaces (id, org_id, name) VALUES (:id, :org, 'Main')"),
        {"id": uuid.uuid4(), "org": org_b},
    )
    await owner_session.commit()
    return org_a, org_b, workspace_a


async def test_rls_filters_rows_by_tenant(owner_session, app_engine) -> None:  # type: ignore[no-untyped-def]
    org_a, org_b, _ = await _seed_two_orgs(owner_session)

    async with app_engine.connect() as connection, connection.begin():
        await connection.execute(
            text("SELECT set_config('app.org_id', :org, true)"), {"org": str(org_a)}
        )
        visible = await connection.scalar(text("SELECT count(*) FROM workspaces"))

    assert visible == 1

    async with app_engine.connect() as connection, connection.begin():
        await connection.execute(
            text("SELECT set_config('app.org_id', :org, true)"), {"org": str(org_b)}
        )
        slug = await connection.scalar(
            text("SELECT o.slug FROM workspaces w JOIN organizations o ON o.id = w.org_id")
        )

    assert slug == "org-b"


async def test_rls_returns_nothing_without_tenant(app_engine) -> None:  # type: ignore[no-untyped-def]
    async with app_engine.connect() as connection:
        count = await connection.scalar(text("SELECT count(*) FROM documents"))
    assert count == 0


async def test_rls_blocks_cross_tenant_write(owner_session, app_engine) -> None:  # type: ignore[no-untyped-def]
    org_a, org_b, workspace_a = await _seed_two_orgs(owner_session)

    async with app_engine.connect() as connection:
        with pytest.raises(DBAPIError):
            async with connection.begin():
                await connection.execute(
                    text("SELECT set_config('app.org_id', :org, true)"), {"org": str(org_a)}
                )
                await connection.execute(
                    text("INSERT INTO workspaces (id, org_id, name) VALUES (:id, :org, 'Evil')"),
                    {"id": uuid.uuid4(), "org": org_b},
                )


async def test_repository_is_scoped_even_if_called_wrongly(owner_session, app_engine) -> None:  # type: ignore[no-untyped-def]
    from app.db.repositories.workspaces import WorkspaceRepository
    from sqlalchemy.ext.asyncio import async_sessionmaker

    org_a, org_b, _ = await _seed_two_orgs(owner_session)
    factory = async_sessionmaker(app_engine, expire_on_commit=False)

    async with factory() as session:
        await set_tenant(session, org_a)
        repo = WorkspaceRepository(session, org_b)
        workspaces = await repo.list()

    assert workspaces == []

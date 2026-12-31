"""Reference repository behaviour under RLS."""

from __future__ import annotations

import uuid

import pytest
from app.db.enums import DocumentStatus
from app.db.repositories.documents import DocumentRepository
from app.db.repositories.organizations import OrganizationRepository
from app.db.repositories.workspaces import WorkspaceRepository
from app.db.tenant import tenant_transaction
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]


async def test_document_lifecycle(owner_session, app_engine) -> None:  # type: ignore[no-untyped-def]
    org_id, workspace_id = uuid.uuid4(), uuid.uuid4()
    await owner_session.execute(
        text("INSERT INTO organizations (id, name, slug) VALUES (:id, 'Acme', 'acme')"),
        {"id": org_id},
    )
    await owner_session.execute(
        text("INSERT INTO workspaces (id, org_id, name) VALUES (:id, :org, 'Main')"),
        {"id": workspace_id, "org": org_id},
    )
    await owner_session.commit()

    factory = async_sessionmaker(app_engine, expire_on_commit=False)
    async with factory() as session:
        async with tenant_transaction(session, org_id):
            orgs = OrganizationRepository(session)
            assert await orgs.get_by_slug("acme") is not None

            workspaces = WorkspaceRepository(session, org_id)
            assert [w.id for w in await workspaces.list()] == [workspace_id]

            documents = DocumentRepository(session, org_id)
            document = await documents.create(
                workspace_id=workspace_id, title="Balance sheet 2025.pdf", tags=["finance"]
            )
        document_id = document.id

        async with tenant_transaction(session, org_id):
            fetched = await documents.get(document_id)
            assert fetched is not None
            assert fetched.tags == ["finance"]
            assert fetched.status == DocumentStatus.QUEUED.value
            assert len(await documents.list(workspace_id=workspace_id)) == 1
            assert await documents.list(status=DocumentStatus.READY) == []

        async with tenant_transaction(session, org_id):
            await documents.set_status(document_id, DocumentStatus.READY)
        async with tenant_transaction(session, org_id):
            assert [d.id for d in await documents.list(status=DocumentStatus.READY)] == [
                document_id
            ]
            assert await documents.soft_delete(document_id) is True
        async with tenant_transaction(session, org_id):
            assert await documents.get(document_id) is None
            assert await documents.list() == []


async def test_organizations_are_isolated_by_rls(app_engine) -> None:  # type: ignore[no-untyped-def]
    async with app_engine.connect() as connection:
        # No tenant bound: even the tenant root is filtered.
        count = await connection.scalar(text("SELECT count(*) FROM organizations"))
    assert count == 0

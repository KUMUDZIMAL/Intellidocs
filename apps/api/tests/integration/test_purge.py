"""Hard-delete pipeline: vectors, S3 objects and database rows."""

from __future__ import annotations

import uuid

import pytest
from app.services import storage
from app.services.documents import purge_document
from sqlalchemy import text
from tests.integration.test_chat import _fake_dependencies  # noqa: F401  (reuse fixture style)
from tests.integration.test_ingest import _client, _register, _workspace

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]


class FakeVectorStore:
    def __init__(self) -> None:
        self.deleted: list[tuple[str, uuid.UUID]] = []

    async def upsert(self, *, namespace: str, vectors: list[object]) -> None:
        return None

    async def query(self, **_: object) -> list[object]:
        return []

    async def delete_document(self, *, namespace: str, document_id: uuid.UUID) -> None:
        self.deleted.append((namespace, document_id))


async def test_hard_delete_purges_vectors_s3_and_rows(owner_session, storage_ready) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        org_id = uuid.UUID(session["organization"]["id"])
        workspace_id = uuid.UUID(await _workspace(client, str(org_id)))

        document_id = uuid.uuid4()
        version_id = uuid.uuid4()
        chunk_id = uuid.uuid4()
        key = f"orgs/{org_id}/workspaces/{workspace_id}/documents/{document_id}/purge-test.pdf"
        await storage.upload_bytes(key=key, data=b"%PDF-1.4 purge-me\n%%EOF")

        await owner_session.execute(
            text(
                "INSERT INTO documents (id, org_id, workspace_id, title, doc_type, status) "
                "VALUES (:id, :org, :ws, 'Purge me', 'pdf', 'ready')"
            ),
            {"id": document_id, "org": org_id, "ws": workspace_id},
        )
        await owner_session.execute(
            text(
                "INSERT INTO document_versions "
                "(id, document_id, org_id, s3_key, sha256, size_bytes, page_count) "
                "VALUES (:id, :doc, :org, :key, :sha, 20, 1)"
            ),
            {
                "id": version_id,
                "doc": document_id,
                "org": org_id,
                "key": key,
                "sha": uuid.uuid4().hex,
            },
        )
        await owner_session.execute(
            text("UPDATE documents SET current_version_id = :version WHERE id = :id"),
            {"version": version_id, "id": document_id},
        )
        await owner_session.execute(
            text(
                "INSERT INTO chunks "
                "(id, version_id, org_id, chunk_index, text, token_count, page_start, page_end, "
                " chunk_hash, embedding_status) "
                "VALUES (:id, :version, :org, 0, 'Purge body', 3, 1, 1, :hash, 'embedded')"
            ),
            {
                "id": chunk_id,
                "version": version_id,
                "org": org_id,
                "hash": uuid.uuid4().hex,
            },
        )
        await owner_session.commit()

        response = await client.delete(f"/api/v1/documents/{document_id}?hard=true")
        assert response.status_code == 204, response.text

        deleted_at = await owner_session.scalar(
            text("SELECT deleted_at FROM documents WHERE id = :id").bindparams(id=document_id)
        )
        assert deleted_at is not None

        store = FakeVectorStore()
        await purge_document(org_id, document_id, vector_store=store)

        assert store.deleted == [(f"org_{org_id}", document_id)]
        assert await storage.head_object(key) is None

        doc_count = await owner_session.scalar(
            text("SELECT count(*) FROM documents WHERE id = :id").bindparams(id=document_id)
        )
        version_count = await owner_session.scalar(
            text("SELECT count(*) FROM document_versions WHERE document_id = :id").bindparams(
                id=document_id
            )
        )
        chunk_count = await owner_session.scalar(
            text("SELECT count(*) FROM chunks WHERE version_id = :vid").bindparams(vid=version_id)
        )
        assert doc_count == 0
        assert version_count == 0
        assert chunk_count == 0

        purged_audits = await owner_session.scalar(
            text(
                "SELECT count(*) FROM audit_logs WHERE org_id = :org AND action = 'document.purged'"
            ).bindparams(org=org_id)
        )
        assert purged_audits == 1

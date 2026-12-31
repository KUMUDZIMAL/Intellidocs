"""Embedding pipeline with a fake embedder and in-memory vector store."""

from __future__ import annotations

import uuid

import pytest
from app.services.embedding_ingest import embed_document
from app.services.ingest import ingest_document
from app.services.vectorstore import VectorMatch, VectorRecord
from sqlalchemy import text
from tests.integration.test_ingest import (
    PASSWORD,
    _client,
    _register,
    _text_pdf,
    _upload,
    _workspace,
)

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]


class FakeEmbedder:
    def __init__(self, dimension: int = 8) -> None:
        self.dimension = dimension
        self.calls: list[int] = []

    async def embed(
        self, texts: list[str], *, task_type: str = "RETRIEVAL_DOCUMENT"
    ) -> list[list[float]]:
        self.calls.append(len(texts))
        return [[0.01 + index / 100 for index in range(self.dimension)] for _ in texts]


class FakeStore:
    def __init__(self) -> None:
        self.upserts: list[tuple[str, list[VectorRecord]]] = []
        self.deletes: list[tuple[str, uuid.UUID]] = []
        self.vectors: list[VectorRecord] = []
        self.fail = False
        self.empty_query = False

    async def upsert(self, *, namespace: str, vectors: list[VectorRecord]) -> None:
        if self.fail:
            raise RuntimeError("pinecone down")
        self.upserts.append((namespace, vectors))
        self.vectors.extend(vectors)

    async def query(
        self,
        *,
        namespace: str,
        vector: list[float],
        top_k: int,
        metadata_filter: dict[str, object] | None = None,
    ) -> list[VectorMatch]:
        if self.empty_query:
            return []
        matches: list[VectorMatch] = []
        for record in self.vectors:
            metadata = record.metadata
            if metadata_filter:
                workspace = metadata_filter.get("workspace_id")
                if isinstance(workspace, dict) and metadata.get("workspace_id") != workspace.get(
                    "$eq"
                ):
                    continue
                documents = metadata_filter.get("document_id")
                if isinstance(documents, dict) and metadata.get("document_id") not in documents.get(
                    "$in", []
                ):
                    continue
            matches.append(VectorMatch(id=record.id, score=1.0, metadata=record.metadata))
        return matches[:top_k]

    async def delete_document(self, *, namespace: str, document_id: uuid.UUID) -> None:
        self.deletes.append((namespace, document_id))


async def _parsed_document(client) -> dict:  # type: ignore[no-untyped-def]
    session = await _register(client)
    org_id = session["organization"]["id"]
    workspace_id = await _workspace(client, org_id)
    uploaded = await _upload(client, workspace_id, _text_pdf())
    await ingest_document(uuid.UUID(uploaded["document_id"]), uuid.UUID(org_id))
    return {
        "document_id": uploaded["document_id"],
        "org_id": org_id,
        "session": session,
    }


async def _login(client, session) -> None:  # type: ignore[no-untyped-def]
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": session["user"]["email"], "password": PASSWORD},
    )
    assert response.status_code == 200


async def test_embed_document_marks_ready(owner_session, storage_ready, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        context = await _parsed_document(client)
        document_id = uuid.UUID(context["document_id"])
        org_id = uuid.UUID(context["org_id"])

        embedder = FakeEmbedder()
        store = FakeStore()
        monkeypatch.setattr("app.services.embedding_ingest.get_embedder", lambda _s=None: embedder)
        monkeypatch.setattr("app.services.embedding_ingest.get_vector_store", lambda _s=None: store)

        await embed_document(document_id, org_id)

        chunk_count = await owner_session.scalar(
            text("SELECT count(*) FROM chunks WHERE org_id = :org").bindparams(org=org_id)
        )
        embedded = await owner_session.scalar(
            text(
                "SELECT count(*) FROM chunks WHERE org_id = :org AND embedding_status = 'embedded'"
            ).bindparams(org=org_id)
        )
        assert embedded == chunk_count

        assert len(store.upserts) == 1
        namespace, vectors = store.upserts[0]
        assert namespace == f"org_{org_id}"
        assert len(vectors) == chunk_count
        metadata = vectors[0].metadata
        assert metadata["document_id"] == str(document_id)
        assert metadata["org_id"] == str(org_id)
        assert "page_start" in metadata and "chunk_index" in metadata

        await _login(client, context["session"])
        document = await client.get(f"/api/v1/documents/{document_id}")
        assert document.json()["status"] == "ready"

        # A second run is a no-op because every chunk is embedded.
        await embed_document(document_id, org_id)
        assert len(store.upserts) == 1


async def test_embed_failure_restores_parsed_state(
    owner_session, storage_ready, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        context = await _parsed_document(client)
        document_id = uuid.UUID(context["document_id"])
        org_id = uuid.UUID(context["org_id"])

        embedder = FakeEmbedder()
        store = FakeStore()
        store.fail = True
        monkeypatch.setattr("app.services.embedding_ingest.get_embedder", lambda _s=None: embedder)
        monkeypatch.setattr("app.services.embedding_ingest.get_vector_store", lambda _s=None: store)

        with pytest.raises(RuntimeError):
            await embed_document(document_id, org_id)

        failed = await owner_session.scalar(
            text(
                "SELECT count(*) FROM chunks WHERE org_id = :org AND embedding_status = 'failed'"
            ).bindparams(org=org_id)
        )
        assert failed and failed > 0

        await _login(client, context["session"])
        document = await client.get(f"/api/v1/documents/{document_id}")
        assert document.json()["status"] == "parsed"

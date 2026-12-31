"""Hybrid search integration: dense + BM25 + filters."""

from __future__ import annotations

import uuid

import pytest
from app.services.embedding_ingest import embed_document
from app.services.ingest import ingest_document
from tests.integration.test_embedding import FakeEmbedder, FakeStore
from tests.integration.test_ingest import (
    _client,
    _register,
    _text_pdf,
    _upload,
    _workspace,
)

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]


async def _prepared(client, monkeypatch):  # type: ignore[no-untyped-def]
    session = await _register(client)
    org_id = session["organization"]["id"]
    workspace_id = await _workspace(client, org_id)
    uploaded = await _upload(client, workspace_id, _text_pdf())
    await ingest_document(uuid.UUID(uploaded["document_id"]), uuid.UUID(org_id))

    embedder = FakeEmbedder()
    store = FakeStore()
    monkeypatch.setattr("app.services.embedding_ingest.get_embedder", lambda _s=None: embedder)
    monkeypatch.setattr("app.services.embedding_ingest.get_vector_store", lambda _s=None: store)
    await embed_document(uuid.UUID(uploaded["document_id"]), uuid.UUID(org_id))

    monkeypatch.setattr("app.services.search.get_embedder", lambda _s=None: embedder)
    monkeypatch.setattr("app.services.search.get_vector_store", lambda _s=None: store)
    return {
        "org_id": org_id,
        "workspace_id": workspace_id,
        "document_id": uploaded["document_id"],
        "store": store,
    }


async def test_hybrid_search_returns_citations(owner_session, storage_ready, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        context = await _prepared(client, monkeypatch)

        response = await client.post(
            f"/api/v1/workspaces/{context['workspace_id']}/search",
            json={"query": "revenue"},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["results"], body
        first = body["results"][0]
        assert first["document_id"] == context["document_id"]
        assert first["page_start"] >= 1
        assert first["page_end"] >= first["page_start"]
        assert first["document_title"]
        assert body["dense_hits"] >= 1
        assert body["bm25_hits"] >= 1
        assert body["reranked"] is False
        assert "bm25" in body["timings_ms"]


async def test_bm25_fallback_when_dense_empty(owner_session, storage_ready, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        context = await _prepared(client, monkeypatch)
        context["store"].empty_query = True

        response = await client.post(
            f"/api/v1/workspaces/{context['workspace_id']}/search",
            json={"query": "liabilities"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["dense_hits"] == 0
        assert body["bm25_hits"] >= 1
        assert any("Trade payables" in hit["text"] for hit in body["results"])


async def test_filters_and_workspace_isolation(owner_session, storage_ready, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        context = await _prepared(client, monkeypatch)

        filtered = await client.post(
            f"/api/v1/workspaces/{context['workspace_id']}/search",
            json={
                "query": "revenue",
                "filters": {"document_ids": [str(uuid.uuid4())]},
            },
        )
        assert filtered.status_code == 200
        assert filtered.json()["results"] == []

        missing = await client.post(
            f"/api/v1/workspaces/{uuid.uuid4()}/search",
            json={"query": "revenue"},
        )
        assert missing.status_code == 404

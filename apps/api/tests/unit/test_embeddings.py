"""Unit tests for the Gemini embedder and Pinecone REST client."""

from __future__ import annotations

import json
import uuid

import httpx
import pytest
from app.services.embeddings import EmbeddingError, GeminiEmbedder
from app.services.vectorstore import PineconeRestStore, VectorRecord

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_gemini_embedder_batches_and_validates_dimensions() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(len(body["requests"]))
        assert request.url.params["key"] == "test-key"
        return httpx.Response(
            200,
            json={"embeddings": [{"values": [0.1] * 8} for _ in body["requests"]]},
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    embedder = GeminiEmbedder(
        api_key="test-key",
        model="gemini-embedding-001",
        dimension=8,
        batch_size=2,
        client=client,
    )

    vectors = await embedder.embed(["a", "b", "c"])

    assert calls == [2, 1]
    assert len(vectors) == 3
    assert all(len(vector) == 8 for vector in vectors)
    await client.aclose()


async def test_gemini_embedder_requires_key() -> None:
    embedder = GeminiEmbedder(api_key="", model="gemini-embedding-001", dimension=8, batch_size=2)

    with pytest.raises(EmbeddingError):
        await embedder.embed(["text"])


async def test_pinecone_upsert_and_delete_payloads() -> None:
    captured: list[tuple[str, dict[str, object]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        captured.append((request.url.path, payload))
        assert request.headers["Api-Key"] == "pc-key"
        return httpx.Response(200, json={})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    store = PineconeRestStore(
        api_key="pc-key", index_name="intellidocs-dev", host="https://pc.local", client=client
    )

    document_id = uuid.uuid4()
    await store.upsert(
        namespace="org_abc",
        vectors=[
            VectorRecord(
                id="v1:0",
                values=[0.1, 0.2],
                metadata={"document_id": str(document_id), "page_start": 1},
            )
        ],
    )
    await store.delete_document(namespace="org_abc", document_id=document_id)

    upsert_path, upsert_payload = captured[0]
    delete_path, delete_payload = captured[1]
    assert upsert_path.endswith("/vectors/upsert")
    assert upsert_payload["namespace"] == "org_abc"
    assert upsert_payload["vectors"][0]["id"] == "v1:0"
    assert delete_path.endswith("/vectors/delete")
    assert delete_payload["filter"]["document_id"]["$eq"] == str(document_id)
    await client.aclose()

"""Vector store abstraction. Pinecone is the default; Phase 8 may add pgvector."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from typing import Protocol

import httpx
import structlog

from app.core.config import Settings, get_settings

logger = structlog.get_logger(__name__)

CONTROL_PLANE = "https://api.pinecone.io"
API_VERSION = "2024-10"
UPSERT_BATCH = 100


class VectorStoreError(RuntimeError):
    """Raised when the vector index cannot be reached or rejects a write."""


@dataclass(slots=True)
class VectorRecord:
    id: str
    values: list[float]
    metadata: dict[str, object]


@dataclass(slots=True)
class VectorMatch:
    id: str
    score: float
    metadata: dict[str, object]


class VectorStore(Protocol):
    async def upsert(self, *, namespace: str, vectors: list[VectorRecord]) -> None: ...

    async def query(
        self,
        *,
        namespace: str,
        vector: list[float],
        top_k: int,
        metadata_filter: dict[str, object] | None = None,
    ) -> list[VectorMatch]: ...

    async def delete_document(self, *, namespace: str, document_id: uuid.UUID) -> None: ...


def namespace_for_org(org_id: uuid.UUID) -> str:
    return f"org_{org_id}"


class PineconeRestStore:
    def __init__(
        self,
        *,
        api_key: str,
        index_name: str,
        host: str | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._index_name = index_name
        self._host = host.rstrip("/") if host else None
        self._client = client

    @property
    def _headers(self) -> dict[str, str]:
        return {"Api-Key": self._api_key, "X-Pinecone-API-Version": API_VERSION}

    async def _request(self, method: str, url: str, **kwargs: object) -> httpx.Response:
        last_error: Exception | None = None
        for attempt in range(3):
            client = self._client or httpx.AsyncClient(timeout=30)
            owns_client = self._client is None
            try:
                response = await client.request(
                    method,
                    url,
                    headers=self._headers,
                    **kwargs,  # type: ignore[arg-type]
                )
            finally:
                if owns_client:
                    await client.aclose()
            if response.status_code in {429, 500, 502, 503, 504}:
                last_error = VectorStoreError(f"Pinecone transient status {response.status_code}")
                await asyncio.sleep(1.5 * (2**attempt))
                continue
            return response
        raise last_error or VectorStoreError("Pinecone request failed")

    async def _resolve_host(self) -> str:
        if self._host:
            return self._host
        if not self._api_key:
            raise VectorStoreError("PINECONE_API_KEY is not configured")
        response = await self._request("GET", f"{CONTROL_PLANE}/indexes/{self._index_name}")
        if response.status_code != 200:
            raise VectorStoreError(
                f"Could not describe index {self._index_name}: {response.text[:200]}"
            )
        host = str(response.json().get("host") or "")
        if not host:
            raise VectorStoreError("Pinecone index has no host")
        self._host = f"https://{host}" if not host.startswith("http") else host
        return self._host

    async def upsert(self, *, namespace: str, vectors: list[VectorRecord]) -> None:
        if not vectors:
            return
        if not self._api_key:
            raise VectorStoreError("PINECONE_API_KEY is not configured")
        host = await self._resolve_host()
        for start in range(0, len(vectors), UPSERT_BATCH):
            batch = vectors[start : start + UPSERT_BATCH]
            payload = {
                "namespace": namespace,
                "vectors": [
                    {"id": record.id, "values": record.values, "metadata": record.metadata}
                    for record in batch
                ],
            }
            response = await self._request("POST", f"{host}/vectors/upsert", json=payload)
            if response.status_code not in {200, 201}:
                raise VectorStoreError(
                    f"Pinecone upsert failed ({response.status_code}): {response.text[:200]}"
                )
        logger.info("vectors_upserted", namespace=namespace, count=len(vectors))

    async def query(
        self,
        *,
        namespace: str,
        vector: list[float],
        top_k: int,
        metadata_filter: dict[str, object] | None = None,
    ) -> list[VectorMatch]:
        if not self._api_key:
            raise VectorStoreError("PINECONE_API_KEY is not configured")
        host = await self._resolve_host()
        payload: dict[str, object] = {
            "namespace": namespace,
            "vector": vector,
            "topK": top_k,
            "includeMetadata": True,
        }
        if metadata_filter:
            payload["filter"] = metadata_filter
        response = await self._request("POST", f"{host}/query", json=payload)
        if response.status_code != 200:
            raise VectorStoreError(
                f"Pinecone query failed ({response.status_code}): {response.text[:200]}"
            )
        return [
            VectorMatch(
                id=str(match.get("id", "")),
                score=float(match.get("score", 0.0)),
                metadata=dict(match.get("metadata") or {}),
            )
            for match in response.json().get("matches", [])
        ]

    async def delete_document(self, *, namespace: str, document_id: uuid.UUID) -> None:
        if not self._api_key:
            raise VectorStoreError("PINECONE_API_KEY is not configured")
        host = await self._resolve_host()
        payload = {
            "namespace": namespace,
            "filter": {"document_id": {"$eq": str(document_id)}},
        }
        response = await self._request("POST", f"{host}/vectors/delete", json=payload)
        if response.status_code not in {200, 202}:
            raise VectorStoreError(
                f"Pinecone delete failed ({response.status_code}): {response.text[:200]}"
            )


def get_vector_store(settings: Settings | None = None) -> VectorStore:
    settings = settings or get_settings()
    return PineconeRestStore(
        api_key=settings.pinecone_api_key or "",
        index_name=settings.pinecone_index,
        host=settings.pinecone_host,
    )

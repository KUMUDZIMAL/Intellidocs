"""Embedding providers (Gemini REST) with batching and retries."""

from __future__ import annotations

import asyncio
from typing import Protocol

import httpx
import structlog

from app.core.config import Settings, get_settings

logger = structlog.get_logger(__name__)

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"


class EmbeddingError(RuntimeError):
    """Raised when embeddings cannot be produced."""


class Embedder(Protocol):
    async def embed(
        self, texts: list[str], *, task_type: str = "RETRIEVAL_DOCUMENT"
    ) -> list[list[float]]: ...


class GeminiEmbedder:
    """Calls Gemini ``batchEmbedContents`` in chunks of ``embedding_batch_size``."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        dimension: int,
        batch_size: int,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._dimension = dimension
        self._batch_size = batch_size
        self._client = client

    async def _post(self, texts: list[str], task_type: str) -> list[list[float]]:
        payload = {
            "requests": [
                {
                    "model": f"models/{self._model}",
                    "content": {"parts": [{"text": text}]},
                    "taskType": task_type,
                    "outputDimensionality": self._dimension,
                }
                for text in texts
            ]
        }
        url = f"{GEMINI_BASE}/models/{self._model}:batchEmbedContents"
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                client = self._client or httpx.AsyncClient(timeout=60)
                owns_client = self._client is None
                try:
                    response = await client.post(url, params={"key": self._api_key}, json=payload)
                finally:
                    if owns_client:
                        await client.aclose()
                if response.status_code in {429, 500, 502, 503, 504}:
                    raise EmbeddingError(f"Gemini transient status {response.status_code}")
                if response.status_code != 200:
                    raise EmbeddingError(
                        f"Gemini embedding failed ({response.status_code}): {response.text[:200]}"
                    )
                embeddings = response.json().get("embeddings", [])
                if len(embeddings) != len(texts):
                    raise EmbeddingError("Gemini returned the wrong number of embeddings")
                values: list[list[float]] = []
                for item in embeddings:
                    vector = [float(value) for value in item.get("values", [])]
                    if len(vector) != self._dimension:
                        raise EmbeddingError(
                            f"Expected dimension {self._dimension}, got {len(vector)}"
                        )
                    values.append(vector)
                return values
            except (httpx.HTTPError, EmbeddingError) as exc:
                last_error = exc
                if attempt < 2:
                    await asyncio.sleep(1.5 * (2**attempt))
        raise EmbeddingError(str(last_error or "embedding failed"))

    async def embed(
        self, texts: list[str], *, task_type: str = "RETRIEVAL_DOCUMENT"
    ) -> list[list[float]]:
        if not self._api_key:
            raise EmbeddingError("GEMINI_API_KEY is not configured")
        results: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            results.extend(await self._post(batch, task_type))
        logger.info("embeddings_generated", count=len(results), model=self._model)
        return results


def get_embedder(settings: Settings | None = None) -> Embedder:
    settings = settings or get_settings()
    if settings.embedding_provider.lower() != "gemini":
        raise EmbeddingError(f"Unsupported embedding provider: {settings.embedding_provider}")
    return GeminiEmbedder(
        api_key=settings.gemini_api_key or "",
        model=settings.embedding_model,
        dimension=settings.embedding_dim,
        batch_size=settings.embedding_batch_size,
    )

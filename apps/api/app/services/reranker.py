"""Cross-encoder reranking via Cohere (optional, graceful fallback)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import httpx
import structlog

from app.core.config import Settings, get_settings

logger = structlog.get_logger(__name__)

COHERE_RERANK_URL = "https://api.cohere.com/v2/rerank"


@dataclass(slots=True)
class RerankHit:
    index: int
    score: float


class Reranker(Protocol):
    async def rerank(self, *, query: str, documents: list[str], top_n: int) -> list[RerankHit]: ...


class CohereReranker:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._client = client

    async def rerank(self, *, query: str, documents: list[str], top_n: int) -> list[RerankHit]:
        payload = {
            "model": self._model,
            "query": query,
            "documents": [{"text": document} for document in documents],
            "top_n": top_n,
        }
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=20)
        try:
            response = await client.post(
                COHERE_RERANK_URL,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json=payload,
            )
        finally:
            if owns_client:
                await client.aclose()
        if response.status_code != 200:
            raise RuntimeError(
                f"Cohere rerank failed ({response.status_code}): {response.text[:200]}"
            )
        results = response.json().get("results", [])
        return [
            RerankHit(index=int(item["index"]), score=float(item["relevance_score"]))
            for item in results
        ]


def get_reranker(settings: Settings | None = None) -> Reranker | None:
    settings = settings or get_settings()
    if not settings.rerank_enabled or not settings.cohere_api_key:
        return None
    return CohereReranker(api_key=settings.cohere_api_key, model=settings.rerank_model)

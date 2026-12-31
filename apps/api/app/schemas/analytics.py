"""Retrieval analytics models."""

from __future__ import annotations

from pydantic import BaseModel


class RetrievalStats(BaseModel):
    days: int
    searches: int
    zero_result_searches: int
    avg_results: float
    avg_dense_hits: float
    avg_bm25_hits: float
    p50_latency_ms: float
    p95_latency_ms: float
    reranked_rate: float

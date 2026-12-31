"""Search request/response models."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class SearchFilters(BaseModel):
    document_ids: list[uuid.UUID] | None = None
    tags: list[str] | None = Field(default=None, max_length=20)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    filters: SearchFilters | None = None
    top_k: int | None = Field(default=None, ge=1, le=30)
    include_answer: bool = Field(
        default=False,
        description="Also generate an AI answer with verified citations from the retrieved hits",
    )


class SearchHit(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    version_id: uuid.UUID
    page_start: int
    page_end: int
    section: str | None
    text: str
    score: float
    dense_score: float | None = None
    bm25_score: float | None = None
    rerank_score: float | None = None


class SearchAnswerCitation(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    page_no: int | None = None
    quote: str
    verified: bool


class SearchResponse(BaseModel):
    query: str
    rewritten_query: str
    results: list[SearchHit]
    dense_hits: int
    bm25_hits: int
    reranked: bool
    timings_ms: dict[str, float]
    answer: str | None = None
    answer_mode: str | None = None
    answer_verified: bool | None = None
    grounding: float | None = None
    answer_citations: list[SearchAnswerCitation] = Field(default_factory=list)


class SearchHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    query: str
    rewritten_query: str
    result_count: int
    dense_hits: int
    bm25_hits: int
    latency_ms: int
    reranked: bool
    created_at: datetime

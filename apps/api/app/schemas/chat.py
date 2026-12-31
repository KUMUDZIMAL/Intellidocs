"""Chat conversation and message models."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)


class ConversationSummary(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    title: str
    doc_scope: list[uuid.UUID] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CitationRead(BaseModel):
    chunk_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    document_title: str | None = None
    page_no: int | None = None
    quote: str
    verified: bool
    score: float | None = None


class MessageRead(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    created_at: datetime
    token_usage: dict[str, object] = Field(default_factory=dict)
    citations: list[CitationRead] = Field(default_factory=list)


class ConversationDetail(ConversationSummary):
    messages: list[MessageRead] = Field(default_factory=list)


class ChatTurnRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class ChatTurnResponse(BaseModel):
    message: MessageRead


class ConversationList(BaseModel):
    items: list[ConversationSummary]

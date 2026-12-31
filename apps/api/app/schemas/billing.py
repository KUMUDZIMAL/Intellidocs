"""Usage, subscription and audit models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class UsageSummary(BaseModel):
    period: str
    plan: str
    pages_used: int
    pages_limit: int | None
    tokens_used: int
    embedding_tokens_used: int
    tokens_limit: int | None
    queries_used: int
    queries_limit: int | None
    rerank_calls_used: int
    storage_used_bytes: int
    storage_limit_bytes: int | None


class SubscriptionRead(BaseModel):
    plan: str
    status: str
    limits: dict[str, int] = {}
    current_period_end: datetime | None = None
    can_change_plan: bool = True


class PlanChangeRequest(BaseModel):
    plan: Literal["free", "team", "business"]


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_id: uuid.UUID | None
    action: str
    target_type: str | None
    target_id: str | None
    ip: str | None
    meta: dict[str, Any] = {}
    created_at: datetime

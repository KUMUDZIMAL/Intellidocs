"""Report request/response models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ReportCreate(BaseModel):
    kind: Literal["answer", "comparison", "extraction"]
    source_id: uuid.UUID
    title: str | None = Field(default=None, max_length=300)


class ReportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID | None = None
    title: str | None
    kind: str
    source_id: uuid.UUID | None
    status: str
    error: str | None
    created_at: datetime
    updated_at: datetime


class ReportDownload(BaseModel):
    url: str
    expires_in: int

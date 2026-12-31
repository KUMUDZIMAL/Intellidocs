"""Structured extraction and comparison models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ExtractionCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str = Field(min_length=1, max_length=200)
    document_ids: list[uuid.UUID] = Field(min_length=1, max_length=10)
    schema_: dict[str, Any] = Field(alias="schema")


class ExtractionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: uuid.UUID
    workspace_id: uuid.UUID | None = None
    name: str
    document_ids: list[uuid.UUID]
    json_schema: dict[str, Any] = Field(validation_alias="schema", serialization_alias="schema")
    result: dict[str, Any] | None
    status: str
    error: str | None
    created_at: datetime
    updated_at: datetime


class ComparisonCreate(BaseModel):
    document_ids: list[uuid.UUID] = Field(min_length=2, max_length=5)
    aspects: list[str] = Field(default_factory=list, max_length=10)


class ComparisonRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID | None = None
    document_ids: list[uuid.UUID]
    aspects: list[str]
    result: dict[str, Any] | None
    status: str
    error: str | None
    created_at: datetime
    updated_at: datetime

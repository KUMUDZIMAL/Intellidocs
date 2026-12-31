"""Document upload and library models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

PDF_MIME = "application/pdf"
SHA256 = r"^[a-f0-9]{64}$"


class UploadIntentRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: Literal["application/pdf"] = "application/pdf"
    size_bytes: int = Field(gt=0)
    sha256: str = Field(pattern=SHA256, description="Lowercase hex SHA-256 of the file")


class UploadIntentResponse(BaseModel):
    document_id: uuid.UUID
    version_id: uuid.UUID
    upload_url: str
    method: str = "PUT"
    headers: dict[str, str]
    expires_in: int


class CommitUploadRequest(BaseModel):
    sha256: str = Field(pattern=SHA256)


class DocumentSummary(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    title: str
    status: str
    doc_type: str
    tags: list[str]
    page_count: int
    size_bytes: int
    created_at: datetime
    updated_at: datetime


class DocumentList(BaseModel):
    items: list[DocumentSummary]
    total: int
    limit: int
    offset: int


class DocumentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    doc_type: str | None = Field(default=None, min_length=1, max_length=40)
    tags: list[str] | None = Field(default=None, max_length=50)


class DownloadUrlResponse(BaseModel):
    url: str
    expires_in: int
    filename: str


class StorageUsage(BaseModel):
    used_bytes: int
    limit_bytes: int
    document_count: int


class PageRead(BaseModel):
    page_no: int
    char_count: int
    ocr_confidence: float | None
    width: int | None
    height: int | None
    text: str


class DocumentPages(BaseModel):
    document_id: uuid.UUID
    page_count: int
    chunk_count: int
    ocr_used: bool
    pages: list[PageRead]

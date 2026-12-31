"""Dashboard overview models for the academic workspace."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class DashboardStats(BaseModel):
    projects: int
    documents: int
    ready_documents: int
    processing_documents: int
    conversations: int
    comparisons: int
    extractions: int
    reports: int
    searches: int


class DashboardProject(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    created_at: datetime
    updated_at: datetime
    document_count: int = 0
    ready_count: int = 0
    conversation_count: int = 0
    comparison_count: int = 0
    report_count: int = 0


class DashboardDocument(BaseModel):
    id: uuid.UUID
    title: str
    workspace_id: uuid.UUID
    workspace_name: str
    status: str
    updated_at: datetime


class DashboardConversation(BaseModel):
    id: uuid.UUID
    title: str
    workspace_id: uuid.UUID
    workspace_name: str
    updated_at: datetime


class DashboardComparison(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID | None
    workspace_name: str
    aspects: list[str]
    status: str
    created_at: datetime


class DashboardReport(BaseModel):
    id: uuid.UUID
    title: str | None
    kind: str
    workspace_id: uuid.UUID | None
    workspace_name: str
    status: str
    created_at: datetime


class DashboardSearch(BaseModel):
    id: uuid.UUID
    query: str
    workspace_id: uuid.UUID
    workspace_name: str
    result_count: int
    created_at: datetime


class DashboardResponse(BaseModel):
    stats: DashboardStats
    projects: list[DashboardProject]
    recent_documents: list[DashboardDocument]
    recent_conversations: list[DashboardConversation]
    recent_comparisons: list[DashboardComparison]
    recent_reports: list[DashboardReport]
    recent_searches: list[DashboardSearch]

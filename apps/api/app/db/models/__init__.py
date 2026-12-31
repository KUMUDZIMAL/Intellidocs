"""ORM models. Importing this package registers every table on ``Base.metadata``."""

from __future__ import annotations

from app.db.models.chunk import Chunk
from app.db.models.citation import MessageCitation
from app.db.models.conversation import Conversation, Message
from app.db.models.document import Document, DocumentVersion
from app.db.models.ingestion_job import IngestionJob
from app.db.models.intelligence import Comparison, Extraction
from app.db.models.invitation import Invitation
from app.db.models.membership import Membership
from app.db.models.organization import Organization
from app.db.models.page import Page
from app.db.models.report import Report
from app.db.models.retrieval_event import RetrievalEvent
from app.db.models.usage import ApiKey, AuditLog, Subscription, UsageCounter, UsageEvent
from app.db.models.user import User
from app.db.models.workspace import Workspace

#: Every table carrying an ``org_id`` (or the org id itself) protected by RLS.
TENANT_TABLES: tuple[str, ...] = (
    "organizations",
    "memberships",
    "invitations",
    "workspaces",
    "documents",
    "document_versions",
    "pages",
    "chunks",
    "ingestion_jobs",
    "conversations",
    "messages",
    "message_citations",
    "extractions",
    "comparisons",
    "reports",
    "retrieval_events",
    "usage_events",
    "usage_counters",
    "subscriptions",
    "api_keys",
    "audit_logs",
)

#: ``users`` is global; access is mediated through memberships.
GLOBAL_TABLES: tuple[str, ...] = ("users",)

__all__ = [
    "ApiKey",
    "AuditLog",
    "Chunk",
    "Comparison",
    "Conversation",
    "Document",
    "DocumentVersion",
    "Extraction",
    "GLOBAL_TABLES",
    "IngestionJob",
    "Invitation",
    "Membership",
    "Message",
    "MessageCitation",
    "Organization",
    "Page",
    "Report",
    "RetrievalEvent",
    "Subscription",
    "TENANT_TABLES",
    "UsageCounter",
    "UsageEvent",
    "User",
    "Workspace",
]

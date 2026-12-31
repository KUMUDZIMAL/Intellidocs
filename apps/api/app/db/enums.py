"""Domain enums mirrored by database CHECK constraints.

Native PostgreSQL enums are deliberately avoided: altering them is painful and
they complicate migrations. The source of truth is this module plus the CHECK
constraint in the matching table.
"""

from __future__ import annotations

from enum import StrEnum


class OrgRole(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"


class UserStatus(StrEnum):
    ACTIVE = "active"
    PENDING = "pending"
    SUSPENDED = "suspended"


class DocumentStatus(StrEnum):
    PENDING_UPLOAD = "pending_upload"
    QUEUED = "queued"
    PARSING = "parsing"
    PARSED = "parsed"
    EMBEDDING = "embedding"
    READY = "ready"
    FAILED = "failed"


class IngestionStage(StrEnum):
    UPLOAD = "upload"
    PARSE = "parse"
    CHUNK = "chunk"
    EMBED = "embed"
    INDEX = "index"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class EmbeddingStatus(StrEnum):
    PENDING = "pending"
    EMBEDDED = "embedded"
    FAILED = "failed"
    SKIPPED = "skipped"


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


class UsageKind(StrEnum):
    LLM_TOKENS = "llm_tokens"
    EMBEDDING_TOKENS = "embedding_tokens"
    PAGES = "pages"
    QUERIES = "queries"
    STORAGE_BYTES = "storage_bytes"
    RERANK_CALLS = "rerank_calls"


class PlanTier(StrEnum):
    FREE = "free"
    TEAM = "team"
    BUSINESS = "business"


class SubscriptionStatus(StrEnum):
    TRIALING = "trialing"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCELED = "canceled"


class ReportKind(StrEnum):
    ANSWER = "answer"
    COMPARISON = "comparison"
    EXTRACTION = "extraction"


def sql_values(enum_type: type[StrEnum]) -> str:
    """Render an enum as a SQL IN list, e.g. ``'a', 'b'``."""
    return ", ".join(f"'{member.value}'" for member in enum_type)

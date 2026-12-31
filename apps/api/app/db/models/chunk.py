"""Chunks are the retrieval unit; vectors live in Pinecone keyed by chunk id."""

from __future__ import annotations

import uuid

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.enums import EmbeddingStatus, sql_values


class Chunk(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "chunks"
    __table_args__ = (
        UniqueConstraint("version_id", "chunk_index"),
        CheckConstraint(
            f"embedding_status IN ({sql_values(EmbeddingStatus)})",
            name="embedding_status_valid",
        ),
        Index("ix_chunks_org_version", "org_id", "version_id"),
    )

    version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("document_versions.id", ondelete="CASCADE"), index=True
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    page_start: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    page_end: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    section: Mapped[str | None] = mapped_column(String(300), nullable=True)
    chunk_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    embedding_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=EmbeddingStatus.PENDING.value
    )
    embedding_model: Mapped[str | None] = mapped_column(String(80), nullable=True)

"""Embed parsed chunks and upsert them into the vector index."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import TypeVar

import structlog
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.auth.audit import record_audit
from app.core.config import get_settings
from app.db.enums import DocumentStatus, EmbeddingStatus, IngestionStage, JobStatus, UsageKind
from app.db.models.chunk import Chunk
from app.db.models.document import Document, DocumentVersion
from app.db.models.ingestion_job import IngestionJob
from app.db.session import get_session_factory
from app.db.tenant import tenant_transaction
from app.services.embeddings import get_embedder
from app.services.parsing import estimate_tokens
from app.services.usage import record_usage_safe
from app.services.vectorstore import (
    VectorRecord,
    get_vector_store,
    namespace_for_org,
)

logger = structlog.get_logger(__name__)

T = TypeVar("T")

EMBEDDED = EmbeddingStatus.EMBEDDED.value
FAILED = EmbeddingStatus.FAILED.value
PENDING = EmbeddingStatus.PENDING.value


def _batched(items: list[T], size: int) -> Iterator[list[T]]:
    for start in range(0, len(items), max(1, size)):
        yield items[start : start + max(1, size)]


async def _mark_failed(
    factory: async_sessionmaker[AsyncSession],
    *,
    org_id: uuid.UUID,
    document_id: uuid.UUID,
    version_id: uuid.UUID,
    job_id: uuid.UUID,
    chunk_ids: list[uuid.UUID],
    error: str,
) -> None:
    async with factory() as session, tenant_transaction(session, org_id):
        if chunk_ids:
            await session.execute(
                update(Chunk).where(Chunk.id.in_(chunk_ids)).values(embedding_status=FAILED)
            )
        document = await session.get(Document, document_id)
        if document is not None:
            document.status = DocumentStatus.PARSED.value
            document.updated_at = datetime.now(UTC)
        job = await session.get(IngestionJob, job_id)
        if job is not None:
            job.status = JobStatus.FAILED.value
            job.error = error[:2000]
            job.attempts = (job.attempts or 0) + 1
        await record_audit(
            session,
            org_id=org_id,
            actor_id=None,
            action="document.embedding_failed",
            target_type="document",
            target_id=str(document_id),
            meta={"error": error[:500], "chunks": len(chunk_ids)},
        )


async def embed_document(document_id: uuid.UUID, org_id: uuid.UUID) -> None:
    """Embed every chunk that is not yet embedded (or uses another model)."""
    settings = get_settings()
    factory = get_session_factory()

    async with factory() as session, tenant_transaction(session, org_id):
        document = await session.get(Document, document_id)
        if document is None or document.deleted_at is not None:
            logger.info("embed_document_missing", document_id=str(document_id))
            return
        if document.current_version_id is None:
            return
        version = await session.get(DocumentVersion, document.current_version_id)
        if version is None:
            return

        chunks = list(
            (
                await session.scalars(
                    select(Chunk)
                    .where(
                        Chunk.version_id == version.id,
                        or_(
                            Chunk.embedding_status != EMBEDDED,
                            Chunk.embedding_model.is_(None),
                            Chunk.embedding_model != settings.embedding_model,
                        ),
                    )
                    .order_by(Chunk.chunk_index)
                )
            ).all()
        )
        if not chunks:
            if document.status != DocumentStatus.READY.value:
                document.status = DocumentStatus.READY.value
                document.updated_at = datetime.now(UTC)
            return

        document.status = DocumentStatus.EMBEDDING.value
        document.updated_at = datetime.now(UTC)
        job = IngestionJob(
            version_id=version.id,
            org_id=org_id,
            stage=IngestionStage.EMBED.value,
            status=JobStatus.RUNNING.value,
        )
        session.add(job)
        await session.flush()

        job_id = job.id
        version_id = version.id
        workspace_id = document.workspace_id
        doc_type = document.doc_type
        tags = list(document.tags or [])
        metadata_base: dict[str, object] = {
            "org_id": str(org_id),
            "workspace_id": str(workspace_id),
            "document_id": str(document_id),
            "version_id": str(version_id),
            "doc_type": doc_type,
            "tags": tags,
            "created_at": int(version.created_at.timestamp()),
            "embedding_model": settings.embedding_model,
        }
        snapshot = [
            (
                chunk.id,
                chunk.chunk_index,
                chunk.text,
                chunk.page_start,
                chunk.page_end,
                chunk.section,
            )
            for chunk in chunks
        ]

    chunk_ids = [row[0] for row in snapshot]
    namespace = namespace_for_org(org_id)

    try:
        embedder = get_embedder(settings)
        store = get_vector_store(settings)
        vectors: list[VectorRecord] = []
        for batch in _batched(snapshot, settings.embedding_batch_size):
            texts = [row[2] for row in batch]
            values = await embedder.embed(texts)
            for (_, chunk_index, _text, page_start, page_end, section), vector in zip(
                batch, values, strict=True
            ):
                vectors.append(
                    VectorRecord(
                        id=f"{version_id}:{chunk_index}",
                        values=vector,
                        metadata={
                            **metadata_base,
                            "chunk_index": chunk_index,
                            "page_start": page_start,
                            "page_end": page_end,
                            "section": section or "",
                        },
                    )
                )
        await store.upsert(namespace=namespace, vectors=vectors)
    except Exception as exc:
        await _mark_failed(
            factory,
            org_id=org_id,
            document_id=document_id,
            version_id=version_id,
            job_id=job_id,
            chunk_ids=chunk_ids,
            error=str(exc),
        )
        logger.exception("embedding_failed", document_id=str(document_id))
        raise

    async with factory() as session, tenant_transaction(session, org_id):
        await session.execute(
            update(Chunk)
            .where(Chunk.id.in_(chunk_ids))
            .values(embedding_status=EMBEDDED, embedding_model=settings.embedding_model)
        )
        remaining = await session.scalar(
            select(func.count())
            .select_from(Chunk)
            .where(Chunk.version_id == version_id, Chunk.embedding_status != EMBEDDED)
        )
        document = await session.get(Document, document_id)
        if document is not None:
            document.status = (
                DocumentStatus.READY.value if not remaining else DocumentStatus.EMBEDDING.value
            )
            document.updated_at = datetime.now(UTC)
        finished_job = await session.get(IngestionJob, job_id)
        if finished_job is not None:
            finished_job.status = JobStatus.SUCCEEDED.value
            finished_job.timings = {"chunks": len(chunk_ids), "vectors": len(vectors)}
        await record_audit(
            session,
            org_id=org_id,
            actor_id=None,
            action="document.embedded",
            target_type="document",
            target_id=str(document_id),
            meta={
                "chunks": len(chunk_ids),
                "vectors": len(vectors),
                "model": settings.embedding_model,
            },
        )

    embedded_tokens = sum(estimate_tokens(row[2]) for row in snapshot)
    await record_usage_safe(
        session,
        org_id=org_id,
        user_id=None,
        kind=UsageKind.EMBEDDING_TOKENS,
        qty=embedded_tokens,
        meta={"document_id": str(document_id), "chunks": len(chunk_ids)},
    )

    logger.info(
        "embedding_complete",
        document_id=str(document_id),
        chunks=len(chunk_ids),
        vectors=len(vectors),
        namespace=namespace,
    )

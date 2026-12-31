"""Ingestion orchestration: download, parse, OCR, chunk and persist."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from pathlib import Path

import structlog
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.auth.audit import record_audit
from app.core.config import get_settings
from app.db.enums import DocumentStatus, EmbeddingStatus, IngestionStage, JobStatus, UsageKind
from app.db.models.chunk import Chunk
from app.db.models.document import Document, DocumentVersion
from app.db.models.ingestion_job import IngestionJob
from app.db.models.page import Page
from app.db.session import get_session_factory
from app.db.tenant import tenant_transaction
from app.services import storage
from app.services.parsing import parse_document
from app.services.queue import enqueue_embed
from app.services.usage import record_usage_safe

logger = structlog.get_logger(__name__)


async def _mark_failed(
    session_factory: async_sessionmaker[AsyncSession],
    org_id: uuid.UUID,
    document_id: uuid.UUID,
    job_id: uuid.UUID,
    error: str,
) -> None:
    async with session_factory() as session, tenant_transaction(session, org_id):
        document = await session.get(Document, document_id)
        if document is not None:
            document.status = DocumentStatus.FAILED.value
            document.updated_at = datetime.now(UTC)
        failed_job = await session.get(IngestionJob, job_id)
        if failed_job is not None:
            failed_job.status = JobStatus.FAILED.value
            failed_job.error = error[:2000]
            failed_job.attempts = (failed_job.attempts or 0) + 1
        await record_audit(
            session,
            org_id=org_id,
            actor_id=None,
            action="document.ingest_failed",
            target_type="document",
            target_id=str(document_id),
            meta={"error": error[:500]},
        )


async def ingest_document(document_id: uuid.UUID, org_id: uuid.UUID) -> None:
    """Parse one document version. Safe to re-run (pages/chunks are replaced)."""
    settings = get_settings()
    factory = get_session_factory()

    async with factory() as session, tenant_transaction(session, org_id):
        document = await session.get(Document, document_id)
        if document is None or document.deleted_at is not None:
            logger.info("ingest_document_missing", document_id=str(document_id))
            return
        if document.current_version_id is None:
            raise ValueError("Document has no version")
        version = await session.get(DocumentVersion, document.current_version_id)
        if version is None:
            raise ValueError("Document version missing")
        document.status = DocumentStatus.PARSING.value
        job = IngestionJob(
            version_id=version.id,
            org_id=org_id,
            stage=IngestionStage.PARSE.value,
            status=JobStatus.RUNNING.value,
        )
        session.add(job)
        await session.flush()
        job_id = job.id
        version_id = version.id
        s3_key = version.s3_key

    local_path: Path | None = None
    try:
        local_path = await storage.download_to_temp(s3_key)
        pages, chunks = await asyncio.to_thread(parse_document, local_path, settings)
    except Exception as exc:
        await _mark_failed(factory, org_id, document_id, job_id, str(exc))
        logger.exception("ingest_failed", document_id=str(document_id))
        raise
    finally:
        if local_path is not None:
            local_path.unlink(missing_ok=True)

    ocr_pages = sum(1 for page in pages if page.ocr_used)
    async with factory() as session, tenant_transaction(session, org_id):
        await session.execute(delete(Chunk).where(Chunk.version_id == version_id))
        await session.execute(delete(Page).where(Page.version_id == version_id))
        for page in pages:
            session.add(
                Page(
                    version_id=version_id,
                    org_id=org_id,
                    page_no=page.page_no,
                    text=page.text,
                    char_count=page.char_count,
                    ocr_confidence=page.ocr_confidence,
                    width=page.width,
                    height=page.height,
                )
            )
        for chunk in chunks:
            session.add(
                Chunk(
                    version_id=version_id,
                    org_id=org_id,
                    chunk_index=chunk.chunk_index,
                    text=chunk.text,
                    token_count=chunk.token_count,
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    section=chunk.section,
                    chunk_hash=chunk.chunk_hash,
                    embedding_status=EmbeddingStatus.PENDING.value,
                )
            )
        version = await session.get(DocumentVersion, version_id)
        if version is not None:
            version.page_count = len(pages)
            version.ocr_used = ocr_pages > 0
            version.parser_version = settings.parser_version
        document = await session.get(Document, document_id)
        if document is not None:
            document.status = DocumentStatus.PARSED.value
            document.updated_at = datetime.now(UTC)
        finished_job = await session.get(IngestionJob, job_id)
        if finished_job is not None:
            finished_job.status = JobStatus.SUCCEEDED.value
            finished_job.timings = {
                "pages": len(pages),
                "chunks": len(chunks),
                "ocr_pages": ocr_pages,
            }
        await record_audit(
            session,
            org_id=org_id,
            actor_id=None,
            action="document.parsed",
            target_type="document",
            target_id=str(document_id),
            meta={"pages": len(pages), "chunks": len(chunks), "ocr_pages": ocr_pages},
        )

    await record_usage_safe(
        session,
        org_id=org_id,
        user_id=None,
        kind=UsageKind.PAGES,
        qty=len(pages),
        meta={"document_id": str(document_id)},
    )
    logger.info(
        "ingest_complete",
        document_id=str(document_id),
        pages=len(pages),
        chunks=len(chunks),
        ocr_pages=ocr_pages,
    )
    try:
        enqueue_embed(document_id=document_id, org_id=org_id)
    except Exception:
        logger.warning("embed_enqueue_failed", document_id=str(document_id), exc_info=True)

"""Celery embedding task."""

from __future__ import annotations

import asyncio
import uuid

import structlog

from app.services.embedding_ingest import embed_document
from workers.celery_app import celery_app

logger = structlog.get_logger(__name__)


@celery_app.task(
    name="embed.document",
    bind=True,
    max_retries=3,
    default_retry_delay=30,
    acks_late=True,
)
def embed_task(self, *, document_id: str, org_id: str) -> None:  # type: ignore[no-untyped-def]
    try:
        asyncio.run(embed_document(uuid.UUID(document_id), uuid.UUID(org_id)))
    except Exception as exc:  # noqa: BLE001
        logger.warning("embed_task_retry", document_id=document_id, error=str(exc))
        raise self.retry(exc=exc) from exc

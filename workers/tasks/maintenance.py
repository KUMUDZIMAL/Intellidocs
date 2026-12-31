"""Celery maintenance tasks (hard-delete purge)."""

from __future__ import annotations

import asyncio
import uuid

import structlog

from app.services.documents import purge_document
from workers.celery_app import celery_app

logger = structlog.get_logger(__name__)


@celery_app.task(
    name="maintenance.purge_document",
    bind=True,
    max_retries=3,
    default_retry_delay=30,
    acks_late=True,
)
def purge_task(self, *, document_id: str, org_id: str) -> None:  # type: ignore[no-untyped-def]
    try:
        asyncio.run(purge_document(uuid.UUID(org_id), uuid.UUID(document_id)))
    except Exception as exc:  # noqa: BLE001
        logger.warning("purge_task_retry", document_id=document_id, error=str(exc))
        raise self.retry(exc=exc) from exc

"""Celery tasks for structured extraction and comparison."""

from __future__ import annotations

import asyncio
import uuid

import structlog

from app.services.intelligence import run_comparison, run_extraction
from workers.celery_app import celery_app

logger = structlog.get_logger(__name__)


@celery_app.task(
    name="intelligence.extract",
    bind=True,
    max_retries=2,
    default_retry_delay=20,
    acks_late=True,
)
def extract_task(self, *, extraction_id: str, org_id: str) -> None:  # type: ignore[no-untyped-def]
    try:
        asyncio.run(run_extraction(uuid.UUID(org_id), uuid.UUID(extraction_id)))
    except Exception as exc:  # noqa: BLE001
        logger.warning("extract_task_retry", extraction_id=extraction_id, error=str(exc))
        raise self.retry(exc=exc) from exc


@celery_app.task(
    name="intelligence.compare",
    bind=True,
    max_retries=2,
    default_retry_delay=20,
    acks_late=True,
)
def compare_task(self, *, comparison_id: str, org_id: str) -> None:  # type: ignore[no-untyped-def]
    try:
        asyncio.run(run_comparison(uuid.UUID(org_id), uuid.UUID(comparison_id)))
    except Exception as exc:  # noqa: BLE001
        logger.warning("compare_task_retry", comparison_id=comparison_id, error=str(exc))
        raise self.retry(exc=exc) from exc

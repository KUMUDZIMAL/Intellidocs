"""Celery task that renders a report PDF into object storage."""

from __future__ import annotations

import asyncio
import uuid

import structlog

from app.services.reports import run_report
from workers.celery_app import celery_app

logger = structlog.get_logger(__name__)


@celery_app.task(
    name="report.render",
    bind=True,
    max_retries=2,
    default_retry_delay=20,
    acks_late=True,
)
def report_task(self, *, report_id: str, org_id: str) -> None:  # type: ignore[no-untyped-def]
    try:
        asyncio.run(run_report(uuid.UUID(org_id), uuid.UUID(report_id)))
    except Exception as exc:  # noqa: BLE001
        logger.warning("report_task_retry", report_id=report_id, error=str(exc))
        raise self.retry(exc=exc) from exc

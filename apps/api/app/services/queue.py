"""Celery client used by the API to enqueue background work."""

from __future__ import annotations

import uuid
from typing import Any

import structlog
from celery import Celery

from app.core.config import get_settings

logger = structlog.get_logger(__name__)

_client: Celery | None = None


def get_celery() -> Celery:
    global _client
    if _client is None:
        settings = get_settings()
        _client = Celery(
            "intellidocs-client",
            broker=settings.celery_broker_url,
            backend=settings.celery_result_backend,
        )
    return _client


def enqueue_ingest(*, document_id: uuid.UUID, org_id: uuid.UUID) -> None:
    get_celery().send_task(
        "ingest.document",
        kwargs={"document_id": str(document_id), "org_id": str(org_id)},
        queue="ingest",
    )


def enqueue_embed(*, document_id: uuid.UUID, org_id: uuid.UUID) -> None:
    get_celery().send_task(
        "embed.document",
        kwargs={"document_id": str(document_id), "org_id": str(org_id)},
        queue="embed",
    )


def enqueue_extraction(*, extraction_id: uuid.UUID, org_id: uuid.UUID) -> None:
    get_celery().send_task(
        "intelligence.extract",
        kwargs={"extraction_id": str(extraction_id), "org_id": str(org_id)},
        queue="report",
    )


def enqueue_comparison(*, comparison_id: uuid.UUID, org_id: uuid.UUID) -> None:
    get_celery().send_task(
        "intelligence.compare",
        kwargs={"comparison_id": str(comparison_id), "org_id": str(org_id)},
        queue="report",
    )


def enqueue_report(*, report_id: uuid.UUID, org_id: uuid.UUID) -> None:
    get_celery().send_task(
        "report.render",
        kwargs={"report_id": str(report_id), "org_id": str(org_id)},
        queue="report",
    )


def enqueue_purge_document(*, document_id: uuid.UUID, org_id: uuid.UUID) -> None:
    get_celery().send_task(
        "maintenance.purge_document",
        kwargs={"document_id": str(document_id), "org_id": str(org_id)},
        queue="maint",
    )


def enqueue_task(name: str, *, queue: str, kwargs: dict[str, Any]) -> None:
    get_celery().send_task(name, kwargs=kwargs, queue=queue)

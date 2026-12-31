"""Celery application and queue topology (no tasks wired until later phases)."""

from __future__ import annotations

import os

from celery import Celery
from kombu import Queue

BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://redis:6379/1")
RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://redis:6379/2")

QUEUES = ("ingest", "embed", "report", "maint")

celery_app = Celery(
    "intellidocs",
    broker=BROKER_URL,
    backend=RESULT_BACKEND,
    include=["workers.tasks.ingest", "workers.tasks.embed", "workers.tasks.intelligence", "workers.tasks.reports", "workers.tasks.maintenance"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    task_default_queue="ingest",
    task_queues=tuple(Queue(name) for name in QUEUES),
    broker_connection_retry_on_startup=True,
    result_expires=3600,
)

__all__ = ["celery_app", "QUEUES"]

"""Outbound email abstraction.

Phase 4 logs messages (dev outbox); Phase 15 wires SES/SMTP.
"""

from __future__ import annotations

import structlog
from app.core.config import get_settings

logger = structlog.get_logger(__name__)


async def send_email(*, to: str, subject: str, body: str) -> None:
    settings = get_settings()
    logger.info(
        "email_outbox",
        email_from=settings.email_from,
        to=to,
        subject=subject,
        preview=body[:280],
    )

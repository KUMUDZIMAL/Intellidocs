"""Append-only audit trail helper. Call inside a tenant transaction."""

from __future__ import annotations

import uuid

from app.db.models.usage import AuditLog
from sqlalchemy.ext.asyncio import AsyncSession


async def record_audit(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    actor_id: uuid.UUID | None,
    action: str,
    target_type: str | None = None,
    target_id: str | None = None,
    ip: str | None = None,
    meta: dict[str, object] | None = None,
) -> None:
    session.add(
        AuditLog(
            org_id=org_id,
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            ip=ip,
            meta=meta or {},
        )
    )

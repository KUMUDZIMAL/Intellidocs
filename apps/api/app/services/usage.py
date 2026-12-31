"""Plan limits, usage metering and quota enforcement."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.enums import UsageKind
from app.db.models.document import DocumentVersion
from app.db.models.organization import Organization
from app.db.models.usage import Subscription, UsageCounter, UsageEvent
from app.db.tenant import tenant_transaction

logger = structlog.get_logger(__name__)

MB = 1024 * 1024

PLAN_LIMITS: dict[str, dict[str, int]] = {
    "free": {"pages": 200, "tokens": 100_000, "storage_bytes": 2 * 1024 * MB},
    "team": {"pages": 5_000, "tokens": 2_000_000, "storage_bytes": 50 * 1024 * MB},
    "business": {
        "pages": 50_000,
        "tokens": 20_000_000,
        "storage_bytes": 500 * 1024 * MB,
    },
}


@dataclass(slots=True)
class UsageMetric:
    used: int
    limit: int | None


def current_period(moment: datetime | None = None) -> str:
    value = moment or datetime.now(UTC)
    return value.strftime("%Y-%m")


async def get_effective_limits(
    session: AsyncSession, org_id: uuid.UUID
) -> tuple[str, dict[str, int]]:
    """Return (plan, limits). Call inside a tenant transaction."""
    subscription = await session.scalar(select(Subscription).where(Subscription.org_id == org_id))
    plan = subscription.plan if subscription is not None else None
    if not plan:
        plan = await session.scalar(select(Organization.plan).where(Organization.id == org_id))
    plan = str(plan or "free")
    limits = dict(PLAN_LIMITS.get(plan, PLAN_LIMITS["free"]))
    if subscription is not None and isinstance(subscription.limits, dict):
        for key in ("pages", "tokens", "storage_bytes", "queries"):
            raw = subscription.limits.get(key)
            if isinstance(raw, int | float) and raw >= 0:
                limits[key] = int(raw)
    return plan, limits


async def record_usage(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    user_id: uuid.UUID | None,
    kind: UsageKind,
    qty: int,
    meta: dict[str, object] | None = None,
) -> None:
    """Append an event and upsert the monthly counter. Caller owns the transaction."""
    if qty <= 0:
        return
    period = current_period()
    session.add(
        UsageEvent(
            org_id=org_id,
            user_id=user_id,
            kind=kind.value,
            qty=qty,
            meta=meta or {},
        )
    )
    statement = (
        pg_insert(UsageCounter)
        .values(org_id=org_id, period=period, metric=kind.value, used=qty)
        .on_conflict_do_update(
            index_elements=[UsageCounter.org_id, UsageCounter.period, UsageCounter.metric],
            set_={"used": UsageCounter.used + qty},
        )
    )
    await session.execute(statement)


async def record_usage_safe(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    user_id: uuid.UUID | None,
    kind: UsageKind,
    qty: int,
    meta: dict[str, object] | None = None,
) -> None:
    """Best-effort metering in its own transaction; never breaks the caller."""
    if qty <= 0:
        return
    try:
        async with tenant_transaction(session, org_id):
            await record_usage(
                session, org_id=org_id, user_id=user_id, kind=kind, qty=qty, meta=meta
            )
    except Exception:
        logger.warning("usage_record_failed", org_id=str(org_id), metric=kind.value, exc_info=True)


async def _counter_used(session: AsyncSession, org_id: uuid.UUID, metric: str, period: str) -> int:
    used = await session.scalar(
        select(UsageCounter.used).where(
            UsageCounter.org_id == org_id,
            UsageCounter.period == period,
            UsageCounter.metric == metric,
        )
    )
    return int(used or 0)


async def check_quota_in_transaction(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    metric: UsageKind,
    adding: int = 0,
) -> None:
    """Raise 402 when the plan limit for ``metric`` is reached. Caller owns the tx."""
    plan, limits = await get_effective_limits(session, org_id)
    limit_key = {
        UsageKind.PAGES: "pages",
        UsageKind.LLM_TOKENS: "tokens",
        UsageKind.QUERIES: "queries",
        UsageKind.STORAGE_BYTES: "storage_bytes",
    }.get(metric)
    if limit_key is None:
        return
    limit = limits.get(limit_key)
    if limit is None:
        return
    used = await _counter_used(session, org_id, metric.value, current_period())
    if used + max(adding, 0) >= limit:
        raise AppError(
            status_code=402,
            title="Plan limit reached",
            detail=(
                f"The {plan} plan limit for {limit_key} has been reached. "
                "Upgrade your plan to continue."
            ),
            code="quota_exceeded",
        )


async def ensure_quota_available(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    metric: UsageKind,
    adding: int = 0,
) -> None:
    """Transaction-wrapped quota check for callers that are not already in one."""
    async with tenant_transaction(session, org_id):
        await check_quota_in_transaction(session, org_id=org_id, metric=metric, adding=adding)


async def storage_used_bytes(session: AsyncSession, org_id: uuid.UUID) -> int:
    used = await session.scalar(
        select(func.coalesce(func.sum(DocumentVersion.size_bytes), 0)).where(
            DocumentVersion.org_id == org_id
        )
    )
    return int(used or 0)


async def usage_snapshot(
    session: AsyncSession, org_id: uuid.UUID, period: str | None = None
) -> dict[str, Any]:
    """Return usage counters, effective limits and storage totals for an org."""
    period = period or current_period()
    async with tenant_transaction(session, org_id):
        plan, limits = await get_effective_limits(session, org_id)
        rows = (
            await session.scalars(
                select(UsageCounter).where(
                    UsageCounter.org_id == org_id, UsageCounter.period == period
                )
            )
        ).all()
        counters = {row.metric: int(row.used) for row in rows}
        storage = await storage_used_bytes(session, org_id)
    return {
        "period": period,
        "plan": plan,
        "pages_used": counters.get(UsageKind.PAGES.value, 0),
        "pages_limit": limits.get("pages"),
        "tokens_used": counters.get(UsageKind.LLM_TOKENS.value, 0),
        "embedding_tokens_used": counters.get(UsageKind.EMBEDDING_TOKENS.value, 0),
        "tokens_limit": limits.get("tokens"),
        "queries_used": counters.get(UsageKind.QUERIES.value, 0),
        "queries_limit": limits.get("queries"),
        "rerank_calls_used": counters.get(UsageKind.RERANK_CALLS.value, 0),
        "storage_used_bytes": storage,
        "storage_limit_bytes": limits.get("storage_bytes"),
    }

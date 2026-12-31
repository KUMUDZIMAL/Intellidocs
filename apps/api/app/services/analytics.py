"""Aggregate retrieval telemetry for the analytics dashboard."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import Principal
from app.core.errors import AppError
from app.db.tenant import tenant_transaction
from app.schemas.analytics import RetrievalStats

_STATS_SQL = text(
    """
    SELECT
        count(*) AS searches,
        count(*) FILTER (WHERE result_count = 0) AS zero_results,
        coalesce(avg(result_count), 0) AS avg_results,
        coalesce(avg(dense_hits), 0) AS avg_dense,
        coalesce(avg(bm25_hits), 0) AS avg_bm25,
        coalesce(percentile_cont(0.5) WITHIN GROUP (ORDER BY latency_ms), 0) AS p50,
        coalesce(percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms), 0) AS p95,
        coalesce(avg(CASE WHEN reranked THEN 1.0 ELSE 0.0 END), 0) AS reranked_rate
    FROM retrieval_events
    WHERE org_id = :org_id AND created_at >= :since
    """
)


async def retrieval_stats(
    session: AsyncSession, principal: Principal, org_id: uuid.UUID, days: int = 7
) -> RetrievalStats:
    if org_id != principal.org_id:
        raise AppError(status_code=404, title="Organization not found", code="not_found")
    since = datetime.now(UTC) - timedelta(days=max(1, min(days, 90)))
    async with tenant_transaction(session, principal.org_id):
        row = (await session.execute(_STATS_SQL, {"org_id": org_id, "since": since})).one()

    searches = int(row.searches or 0)
    return RetrievalStats(
        days=days,
        searches=searches,
        zero_result_searches=int(row.zero_results or 0),
        avg_results=round(float(row.avg_results or 0), 2),
        avg_dense_hits=round(float(row.avg_dense or 0), 2),
        avg_bm25_hits=round(float(row.avg_bm25 or 0), 2),
        p50_latency_ms=round(float(row.p50 or 0), 1),
        p95_latency_ms=round(float(row.p95 or 0), 1),
        reranked_rate=round(float(row.reranked_rate or 0), 3),
    )

"""Telemetry persistence, stats endpoint and end-to-end eval harness."""

from __future__ import annotations

import uuid

import pytest
from app.services.evaluation import EvalHit, GoldenQuestion, evaluate
from sqlalchemy import text
from tests.integration.test_ingest import _client
from tests.integration.test_search import _prepared

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]


async def test_search_writes_telemetry_and_stats(owner_session, storage_ready, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        context = await _prepared(client, monkeypatch)

        for query in ("revenue", "trade payables"):
            response = await client.post(
                f"/api/v1/workspaces/{context['workspace_id']}/search",
                json={"query": query},
            )
            assert response.status_code == 200, response.text

        events = await owner_session.scalar(
            text("SELECT count(*) FROM retrieval_events WHERE org_id = :org").bindparams(
                org=uuid.UUID(context["org_id"])
            )
        )
        assert events == 2

        stats = await client.get(
            f"/api/v1/organizations/{context['org_id']}/retrieval/stats?days=7"
        )
        assert stats.status_code == 200, stats.text
        body = stats.json()
        assert body["searches"] == 2
        assert body["avg_bm25_hits"] >= 1
        assert 0.0 <= body["reranked_rate"] <= 1.0
        assert body["p50_latency_ms"] >= 0


async def test_eval_harness_scores_prepared_workspace(
    owner_session, storage_ready, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        context = await _prepared(client, monkeypatch)
        questions = [
            GoldenQuestion(
                id="revenue",
                query="What was the change in revenue?",
                expected_title_contains=["Financials"],
                expected_pages=[1],
                must_contain_terms=["Revenue"],
            ),
            GoldenQuestion(
                id="payables",
                query="How did trade payables move?",
                expected_title_contains=["Financials"],
                expected_pages=[2],
                must_contain_terms=["Trade payables"],
            ),
        ]
        prefetched: dict[str, list[EvalHit]] = {}
        for question in questions:
            response = await client.post(
                f"/api/v1/workspaces/{context['workspace_id']}/search",
                json={"query": question.query, "top_k": 5},
            )
            assert response.status_code == 200
            prefetched[question.query] = [
                EvalHit(
                    document_title=hit["document_title"],
                    page_start=hit["page_start"],
                    page_end=hit["page_end"],
                    text=hit["text"],
                    score=hit["score"],
                )
                for hit in response.json()["results"]
            ]

    report = evaluate(questions, lambda query: prefetched.get(query, []), k=5)
    assert report.recall_at_k == 1.0
    assert report.page_validity == 1.0
    assert report.term_coverage == 1.0
    assert report.passed is True

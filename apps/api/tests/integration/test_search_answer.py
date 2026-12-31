"""Search page AI answer: LLM path with verified citations + extractive fallback."""

from __future__ import annotations

import pytest
from tests.integration.test_ingest import _client
from tests.integration.test_search import _prepared

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]

QUOTE = "Revenue for the year increased by ten percent to 4.2 crore rupees"


async def test_search_llm_answer_has_verified_citations(
    owner_session, storage_ready, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    async def fake_generate_json(**_kwargs: object) -> dict[str, object]:
        return {
            "answer": (
                "Revenue increased by ten percent to 4.2 crore rupees [S1]. "
                "It grew across all segments [S1][S2]."
            ),
            "citations": [{"source": 1, "quote": QUOTE}],
            "insufficient_evidence": False,
        }

    async with _client() as client:
        context = await _prepared(client, monkeypatch)
        monkeypatch.setattr("app.services.search.generate_json", fake_generate_json)

        response = await client.post(
            f"/api/v1/workspaces/{context['workspace_id']}/search",
            json={"query": "How did revenue change?", "include_answer": True},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["answer_mode"] == "llm"
        assert body["answer_verified"] is True
        assert body["grounding"] == 1.0
        assert body["answer"] == (
            "Revenue increased by ten percent to 4.2 crore rupees. " "It grew across all segments."
        )
        assert "[S" not in body["answer"]
        assert len(body["answer_citations"]) == 1
        citation = body["answer_citations"][0]
        assert citation["verified"] is True
        assert citation["page_no"] == 1
        assert citation["document_title"] == "Financials"
        assert citation["quote"] == QUOTE
        assert body["results"], "sources must still be returned"

        history = await client.get(f"/api/v1/workspaces/{context['workspace_id']}/search/history")
        assert history.status_code == 200, history.text
        rows = history.json()
        matched = [row for row in rows if row["query"] == "How did revenue change?"]
        assert matched, "search history should record the query for this project"
        assert matched[0]["result_count"] >= 1


async def test_search_extractive_fallback_without_llm(
    owner_session, storage_ready, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    async def no_llm(**_kwargs: object) -> None:
        return None

    async with _client() as client:
        context = await _prepared(client, monkeypatch)
        monkeypatch.setattr("app.services.search.generate_json", no_llm)

        response = await client.post(
            f"/api/v1/workspaces/{context['workspace_id']}/search",
            json={"query": "revenue", "include_answer": True},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["answer_mode"] == "extractive"
        assert body["answer_verified"] is True
        assert "Revenue" in body["answer"]
        assert body["answer_citations"]
        assert all(item["verified"] is True for item in body["answer_citations"])

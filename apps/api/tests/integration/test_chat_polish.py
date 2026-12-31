"""Follow-up condensing, document scope and regenerate flows."""

from __future__ import annotations

import uuid

import pytest
from app.agents.graph import ChatDeps
from app.schemas.search import SearchResponse
from app.services import chat as chat_service
from tests.integration.test_chat import _conversation, _seed_document
from tests.integration.test_ingest import _client, _register, _workspace

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]


def _evidence(document_id: uuid.UUID, chunk_id: uuid.UUID) -> list[dict[str, object]]:
    return [
        {
            "chunk_id": str(chunk_id),
            "document_id": str(document_id),
            "document_title": "Financials 2025",
            "page_start": 1,
            "page_end": 1,
            "section": "Revenue",
            "text": "Revenue increased to 42 crore rupees.",
            "score": 0.9,
        }
    ]


async def test_condense_sees_history_and_scope_filters_search(owner_session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    condense_calls: list[list[dict[str, str]]] = []
    captured_filters: list[object] = []

    async def no_llm(**_kwargs: object) -> None:
        return None

    async def fake_search(session, principal, workspace_id, payload):  # type: ignore[no-untyped-def]
        captured_filters.append(payload.filters)
        return SearchResponse(
            query=payload.query,
            rewritten_query=payload.query,
            results=[],
            dense_hits=0,
            bm25_hits=0,
            reranked=False,
            timings_ms={"total": 0.0},
        )

    async with _client() as client:
        session = await _register(client)
        workspace_id = await _workspace(client, session["organization"]["id"])
        document_id, chunk_id = await _seed_document(
            owner_session, session["organization"]["id"], workspace_id
        )
        created = await client.post(
            f"/api/v1/workspaces/{workspace_id}/conversations",
            json={"title": "Scoped", "document_ids": [str(document_id)]},
        )
        assert created.status_code == 201, created.text
        conversation_id = created.json()["id"]
        evidence = _evidence(document_id, chunk_id)

        async def fake_build(session, principal, workspace_id, settings, document_scope=None):  # type: ignore[no-untyped-def]
            async def retrieve(question: str, history: list[dict[str, str]]):  # type: ignore[no-untyped-def]
                return evidence

            async def answer(question, history, evidence, feedback):  # type: ignore[no-untyped-def]
                return {
                    "answer": f"Answer about {question}",
                    "citations": [{"source": 1, "quote": "Revenue increased to 42 crore rupees."}],
                    "insufficient_evidence": False,
                }

            async def condense(question: str, history: list[dict[str, str]]) -> str:
                condense_calls.append(list(history))
                return question

            return ChatDeps(
                retrieve=retrieve,
                answer=answer,
                condense=condense,
                grounding_threshold=0.6,
                can_repair=False,
            )

        real_build = chat_service.build_dependencies
        monkeypatch.setattr(chat_service, "build_dependencies", fake_build)
        first = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "What was revenue?"},
        )
        assert first.status_code == 200
        second = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "And liabilities?"},
        )
        assert second.status_code == 200
        assert len(condense_calls) == 2
        assert any(
            message["content"] == "What was revenue?" for message in condense_calls[1]
        ), "follow-up condensing did not receive prior turns"

        # Real dependency builder: the conversation doc scope must reach search filters.
        monkeypatch.setattr(chat_service, "build_dependencies", real_build)
        monkeypatch.setattr(chat_service, "hybrid_search", fake_search)
        monkeypatch.setattr(chat_service, "generate_json", no_llm)

        third = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "Scoped question?"},
        )
        assert third.status_code == 200, third.text
        assert captured_filters, "hybrid_search was not called"
        filters = captured_filters[-1]
        assert filters is not None
        assert [str(item) for item in filters.document_ids] == [str(document_id)]  # type: ignore[union-attr]


async def test_regenerate_replaces_last_answer(owner_session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    answers = iter(
        [
            {
                "answer": "First answer.",
                "citations": [{"source": 1, "quote": "Revenue increased to 42 crore rupees."}],
                "insufficient_evidence": False,
            },
            {
                "answer": "Second answer.",
                "citations": [{"source": 1, "quote": "Revenue increased to 42 crore rupees."}],
                "insufficient_evidence": False,
            },
        ]
    )

    async with _client() as client:
        session = await _register(client)
        workspace_id = await _workspace(client, session["organization"]["id"])
        document_id, chunk_id = await _seed_document(
            owner_session, session["organization"]["id"], workspace_id
        )
        evidence = _evidence(document_id, chunk_id)

        async def fake_build(session, principal, workspace_id, settings, document_scope=None):  # type: ignore[no-untyped-def]
            async def retrieve(question: str, history: list[dict[str, str]]):  # type: ignore[no-untyped-def]
                return evidence

            async def answer(question, history, evidence, feedback):  # type: ignore[no-untyped-def]
                return next(answers)

            async def condense(question: str, history: list[dict[str, str]]) -> str:
                return question

            return ChatDeps(
                retrieve=retrieve,
                answer=answer,
                condense=condense,
                grounding_threshold=0.6,
                can_repair=False,
            )

        monkeypatch.setattr(chat_service, "build_dependencies", fake_build)
        conversation_id = await _conversation(client, workspace_id)

        first = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "What was revenue?"},
        )
        assert first.status_code == 200
        assert first.json()["message"]["content"] == "First answer."

        regenerated = await client.post(f"/api/v1/conversations/{conversation_id}/regenerate")
        assert regenerated.status_code == 200, regenerated.text
        assert regenerated.json()["message"]["content"] == "Second answer."
        assert regenerated.json()["message"]["citations"][0]["verified"] is True

        detail = await client.get(f"/api/v1/conversations/{conversation_id}")
        messages = detail.json()["messages"]
        assert [message["role"] for message in messages] == ["user", "assistant"]
        assert messages[1]["content"] == "Second answer."

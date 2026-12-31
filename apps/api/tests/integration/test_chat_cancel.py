"""Cooperative cancellation for streaming chat turns."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from app.agents.graph import ChatDeps
from app.auth.deps import Principal
from app.db.session import get_session_factory
from app.services import chat as chat_service
from app.services.chat import TurnCancelled, run_turn
from tests.integration.test_chat import _conversation, _seed_document
from tests.integration.test_ingest import _client, _register, _workspace

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]


async def test_cancel_event_stops_before_persisting_answer(owner_session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        workspace_id = await _workspace(client, session["organization"]["id"])
        document_id, chunk_id = await _seed_document(
            owner_session, session["organization"]["id"], workspace_id
        )
        evidence = [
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
        conversation_id = await _conversation(client, workspace_id)

        async def fake_build(session, principal, workspace_id, settings, document_scope=None):  # type: ignore[no-untyped-def]
            async def retrieve(question: str, history: list[dict[str, str]]):  # type: ignore[no-untyped-def]
                return evidence

            async def answer(question, history, evidence, feedback):  # type: ignore[no-untyped-def]
                return {
                    "answer": "Should never be persisted.",
                    "citations": [{"source": 1, "quote": "Revenue increased to 42 crore rupees."}],
                    "insufficient_evidence": False,
                }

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
        principal = Principal(
            user_id=uuid.UUID(session["user"]["id"]),
            org_id=uuid.UUID(session["organization"]["id"]),
            role="owner",
            session_id="cancel-test",
            via_cookie=True,
        )
        cancel_event = asyncio.Event()
        cancel_event.set()

        async def emit(_event: dict[str, object]) -> None:
            return None

        factory = get_session_factory()
        async with factory() as db_session:
            with pytest.raises(TurnCancelled):
                await run_turn(
                    db_session,
                    principal,
                    uuid.UUID(conversation_id),
                    "What happened to revenue?",
                    emit,
                    cancel_event=cancel_event,
                )

        detail = await client.get(f"/api/v1/conversations/{conversation_id}")
        messages = detail.json()["messages"]
        assert [message["role"] for message in messages] == ["user"]

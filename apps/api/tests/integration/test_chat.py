"""Chat turns, citation persistence and verification via injected graph deps."""

from __future__ import annotations

import uuid

import pytest
from app.agents.graph import ChatDeps
from sqlalchemy import text
from tests.integration.test_ingest import _client, _register, _workspace

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]


async def _seed_document(
    owner_session, org_id: str, workspace_id: str
) -> tuple[uuid.UUID, uuid.UUID]:
    document_id = uuid.uuid4()
    version_id = uuid.uuid4()
    chunk_id = uuid.uuid4()
    await owner_session.execute(
        text(
            "INSERT INTO documents (id, org_id, workspace_id, title, doc_type, status) "
            "VALUES (:id, :org, :ws, 'Financials 2025', 'pdf', 'ready')"
        ),
        {"id": document_id, "org": uuid.UUID(org_id), "ws": uuid.UUID(workspace_id)},
    )
    await owner_session.execute(
        text(
            "INSERT INTO document_versions "
            "(id, document_id, org_id, s3_key, sha256, size_bytes, page_count) "
            "VALUES (:id, :doc, :org, 'orgs/test/financials.pdf', :sha, 1024, 1)"
        ),
        {
            "id": version_id,
            "doc": document_id,
            "org": uuid.UUID(org_id),
            "sha": uuid.uuid4().hex,
        },
    )
    await owner_session.execute(
        text("UPDATE documents SET current_version_id = :version WHERE id = :id"),
        {"version": version_id, "id": document_id},
    )
    await owner_session.execute(
        text(
            "INSERT INTO chunks "
            "(id, version_id, org_id, chunk_index, text, token_count, page_start, page_end, "
            " chunk_hash, embedding_status) "
            "VALUES (:id, :version, :org, 0, :body, 12, 1, 1, :hash, 'embedded')"
        ),
        {
            "id": chunk_id,
            "version": version_id,
            "org": uuid.UUID(org_id),
            "body": "Revenue increased to 42 crore rupees. Trade payables fell by three percent.",
            "hash": uuid.uuid4().hex,
        },
    )
    await owner_session.commit()
    return document_id, chunk_id


def _fake_dependencies(
    document_id: uuid.UUID, chunk_id: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_build(session, principal, workspace_id, settings, document_scope=None):  # type: ignore[no-untyped-def]
        async def retrieve(question: str, history: list[dict[str, str]]):  # type: ignore[no-untyped-def]
            if "no evidence" in question.lower():
                return []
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

        async def answer(question, history, evidence, feedback):  # type: ignore[no-untyped-def]
            if "fabricate" in question.lower():
                return {
                    "answer": "The firm acquired a competitor.",
                    "citations": [{"source": 1, "quote": "Acquired a competitor in Dubai."}],
                    "insufficient_evidence": False,
                }
            return {
                "answer": "Revenue increased to 42 crore rupees [S1].",
                "citations": [{"source": 1, "quote": "Revenue increased to 42 crore rupees."}],
                "insufficient_evidence": False,
            }

        async def condense(question: str, history: list[dict[str, str]]) -> str:  # type: ignore[no-untyped-def]
            return question

        return ChatDeps(
            retrieve=retrieve,
            answer=answer,
            condense=condense,
            grounding_threshold=0.6,
            can_repair=False,
        )

    monkeypatch.setattr("app.services.chat.build_dependencies", fake_build)


async def _conversation(client, workspace_id: str) -> str:  # type: ignore[no-untyped-def]
    response = await client.post(
        f"/api/v1/workspaces/{workspace_id}/conversations", json={"title": "New chat"}
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


async def test_chat_turn_persists_verified_citations(owner_session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        workspace_id = await _workspace(client, session["organization"]["id"])
        document_id, chunk_id = await _seed_document(
            owner_session, session["organization"]["id"], workspace_id
        )
        _fake_dependencies(document_id, chunk_id, monkeypatch)

        conversation_id = await _conversation(client, workspace_id)
        turn = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "What happened to revenue?"},
        )
        assert turn.status_code == 200, turn.text
        message = turn.json()["message"]
        assert message["content"] == "Revenue increased to 42 crore rupees."
        assert "[S1]" not in message["content"]
        assert message["citations"][0]["verified"] is True
        assert message["token_usage"]["grounding"] == 1.0
        assert message["token_usage"]["verified"] is True

        detail = await client.get(f"/api/v1/conversations/{conversation_id}")
        assert detail.status_code == 200
        body = detail.json()
        assert body["title"] == "What happened to revenue?"
        assert len(body["messages"]) == 2
        assert body["messages"][1]["citations"][0]["document_title"] == "Financials 2025"


async def test_unverified_citation_is_flagged(owner_session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        workspace_id = await _workspace(client, session["organization"]["id"])
        document_id, chunk_id = await _seed_document(
            owner_session, session["organization"]["id"], workspace_id
        )
        _fake_dependencies(document_id, chunk_id, monkeypatch)
        conversation_id = await _conversation(client, workspace_id)

        turn = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "Please fabricate a claim"},
        )
        assert turn.status_code == 200
        message = turn.json()["message"]
        assert message["citations"][0]["verified"] is False
        assert message["token_usage"]["grounding"] == 0.0
        assert message["token_usage"]["verified"] is False


async def test_no_evidence_returns_honest_answer(owner_session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        workspace_id = await _workspace(client, session["organization"]["id"])
        document_id, chunk_id = await _seed_document(
            owner_session, session["organization"]["id"], workspace_id
        )
        _fake_dependencies(document_id, chunk_id, monkeypatch)
        conversation_id = await _conversation(client, workspace_id)

        turn = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "There is no evidence for this"},
        )
        assert turn.status_code == 200
        message = turn.json()["message"]
        assert "could not find supporting evidence" in message["content"].lower()
        assert message["citations"] == []
        assert message["token_usage"]["verified"] is True

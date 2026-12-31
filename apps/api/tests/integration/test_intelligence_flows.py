"""Structured extraction, comparison and export integration flows."""

from __future__ import annotations

import uuid

import pytest
from app.services.intelligence import run_comparison, run_extraction
from sqlalchemy import text
from tests.integration.test_ingest import _client, _register, _workspace

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]

EXTRACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "vendor": {"type": "string"},
        "total": {"type": "number"},
    },
    "required": ["vendor", "total"],
}


async def _seed_doc(owner_session, org_id: str, workspace_id: str, title: str, body: str) -> str:  # type: ignore[no-untyped-def]
    document_id = uuid.uuid4()
    version_id = uuid.uuid4()
    chunk_id = uuid.uuid4()
    org = uuid.UUID(org_id)
    ws = uuid.UUID(workspace_id)
    await owner_session.execute(
        text(
            "INSERT INTO documents (id, org_id, workspace_id, title, doc_type, status) "
            "VALUES (:id, :org, :ws, :title, 'pdf', 'ready')"
        ),
        {"id": document_id, "org": org, "ws": ws, "title": title},
    )
    await owner_session.execute(
        text(
            "INSERT INTO document_versions "
            "(id, document_id, org_id, s3_key, sha256, size_bytes, page_count) "
            "VALUES (:id, :doc, :org, 'orgs/test/doc.pdf', :sha, 1024, 1)"
        ),
        {"id": version_id, "doc": document_id, "org": org, "sha": uuid.uuid4().hex},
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
            "org": org,
            "body": body,
            "hash": uuid.uuid4().hex,
        },
    )
    await owner_session.commit()
    return str(document_id)


async def test_extraction_runs_validates_and_exports(owner_session) -> None:  # type: ignore[no-untyped-def]
    calls: list[str | None] = []

    async def answerer(prompt: str, feedback: str | None) -> dict[str, object] | None:
        calls.append(feedback)
        return {"vendor": "Acme", "total": 100}

    async with _client() as client:
        session = await _register(client)
        workspace_id = await _workspace(client, session["organization"]["id"])
        doc_a = await _seed_doc(
            owner_session, session["organization"]["id"], workspace_id, "Invoice A", "Acme 100"
        )
        doc_b = await _seed_doc(
            owner_session, session["organization"]["id"], workspace_id, "Invoice B", "Beta 200"
        )

        created = await client.post(
            f"/api/v1/workspaces/{workspace_id}/extractions",
            json={
                "name": "Invoice fields",
                "document_ids": [doc_a, doc_b],
                "schema": EXTRACTION_SCHEMA,
            },
        )
        assert created.status_code == 201, created.text
        extraction = created.json()
        assert extraction["status"] == "queued"
        assert extraction["schema"]["type"] == "object"
        extraction_id = extraction["id"]

        await run_extraction(
            uuid.UUID(session["organization"]["id"]), uuid.UUID(extraction_id), answerer=answerer
        )
        assert calls == [None, None]

        fetched = await client.get(f"/api/v1/extractions/{extraction_id}")
        assert fetched.status_code == 200
        body = fetched.json()
        assert body["status"] == "succeeded"
        assert body["error"] is None
        documents = body["result"]["documents"]
        assert len(documents) == 2
        assert documents[0]["data"] == {"vendor": "Acme", "total": 100}
        assert documents[0]["document_title"] == "Invoice A"

        csv_export = await client.get(f"/api/v1/extractions/{extraction_id}/export?format=csv")
        assert csv_export.status_code == 200
        assert "text/csv" in csv_export.headers["content-type"]
        assert "document_title,total,vendor,error" in csv_export.text
        assert "Invoice A,100,Acme," in csv_export.text

        xlsx_export = await client.get(f"/api/v1/extractions/{extraction_id}/export?format=xlsx")
        assert xlsx_export.status_code == 200
        assert "spreadsheetml" in xlsx_export.headers["content-type"]
        assert xlsx_export.content[:2] == b"PK"

        json_export = await client.get(f"/api/v1/extractions/{extraction_id}/export?format=json")
        assert json_export.status_code == 200
        assert json_export.json()["documents"][0]["document_title"] == "Invoice A"


async def test_extraction_retries_then_fails_on_invalid_output(owner_session) -> None:  # type: ignore[no-untyped-def]
    calls: list[str | None] = []

    async def answerer(prompt: str, feedback: str | None) -> dict[str, object] | None:
        calls.append(feedback)
        return {"vendor": 5, "total": "not a number"}

    async with _client() as client:
        session = await _register(client)
        workspace_id = await _workspace(client, session["organization"]["id"])
        doc = await _seed_doc(
            owner_session, session["organization"]["id"], workspace_id, "Invoice A", "Acme 100"
        )
        created = await client.post(
            f"/api/v1/workspaces/{workspace_id}/extractions",
            json={"name": "Bad", "document_ids": [doc], "schema": EXTRACTION_SCHEMA},
        )
        assert created.status_code == 201
        extraction_id = created.json()["id"]

        await run_extraction(
            uuid.UUID(session["organization"]["id"]), uuid.UUID(extraction_id), answerer=answerer
        )

        assert len(calls) == 2
        assert calls[0] is None and calls[1] is not None

        fetched = await client.get(f"/api/v1/extractions/{extraction_id}")
        body = fetched.json()
        assert body["status"] == "failed"
        assert "Validation failed" in (body["error"] or "")
        assert body["result"]["documents"][0]["data"] is None


async def test_extraction_rejects_bad_schema(owner_session) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        workspace_id = await _workspace(client, session["organization"]["id"])
        response = await client.post(
            f"/api/v1/workspaces/{workspace_id}/extractions",
            json={
                "name": "Bad schema",
                "document_ids": [str(uuid.uuid4())],
                "schema": {"type": "string"},
            },
        )
        assert response.status_code == 422
        assert response.json()["code"] == "invalid_schema"


async def test_comparison_verifies_quotes(owner_session) -> None:  # type: ignore[no-untyped-def]
    async def answerer(prompt: str, feedback: str | None) -> dict[str, object] | None:
        return {
            "summary": "Both documents report revenue growth.",
            "rows": [
                {
                    "aspect": "Revenue",
                    "values": [
                        {
                            "source": 1,
                            "value": "42 crore",
                            "quote": "Revenue increased to 42 crore rupees in the current year.",
                        },
                        {
                            "source": 2,
                            "value": "45 crore",
                            "quote": "Revenue grew by eight percent to 45 crore rupees.",
                        },
                        {
                            "source": 2,
                            "value": "Invented",
                            "quote": "This sentence was never written in any document.",
                        },
                    ],
                }
            ],
        }

    async with _client() as client:
        session = await _register(client)
        workspace_id = await _workspace(client, session["organization"]["id"])
        doc_a = await _seed_doc(
            owner_session,
            session["organization"]["id"],
            workspace_id,
            "Financials 2025",
            "Revenue increased to 42 crore rupees in the current year.",
        )
        doc_b = await _seed_doc(
            owner_session,
            session["organization"]["id"],
            workspace_id,
            "Financials 2024",
            "Revenue grew by eight percent to 45 crore rupees.",
        )

        created = await client.post(
            f"/api/v1/workspaces/{workspace_id}/comparisons",
            json={"document_ids": [doc_a, doc_b], "aspects": ["Revenue"]},
        )
        assert created.status_code == 201, created.text
        comparison_id = created.json()["id"]

        await run_comparison(
            uuid.UUID(session["organization"]["id"]), uuid.UUID(comparison_id), answerer=answerer
        )

        fetched = await client.get(f"/api/v1/comparisons/{comparison_id}")
        body = fetched.json()
        assert body["status"] == "succeeded"
        assert body["error"] is None
        rows = body["result"]["rows"]
        assert rows[0]["aspect"] == "Revenue"
        values = rows[0]["values"]
        assert len(values) == 3
        assert values[0]["document_id"] == doc_a
        assert values[0]["document_title"] == "Financials 2025"
        assert values[0]["verified"] is True
        assert values[0]["page"] == 1
        assert values[1]["document_id"] == doc_b
        assert values[1]["verified"] is True
        assert values[2]["verified"] is False
        assert values[2]["page"] is None

        listing = await client.get("/api/v1/comparisons")
        assert listing.status_code == 200
        assert listing.json()[0]["id"] == comparison_id

"""Report creation, rendering to S3Mock and presigned download."""

from __future__ import annotations

import uuid

import httpx
import pytest
from app.db.models.intelligence import Comparison, Extraction
from app.services.reports import run_report
from tests.integration.test_chat import _fake_dependencies, _seed_document
from tests.integration.test_ingest import _client, _register, _workspace

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]


async def test_answer_report_end_to_end(owner_session, storage_ready, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        org_id = session["organization"]["id"]
        workspace_id = await _workspace(client, org_id)
        document_id, chunk_id = await _seed_document(owner_session, org_id, workspace_id)
        _fake_dependencies(document_id, chunk_id, monkeypatch)

        conversation = await client.post(
            f"/api/v1/workspaces/{workspace_id}/conversations", json={"title": "New chat"}
        )
        assert conversation.status_code == 201
        conversation_id = conversation.json()["id"]
        turn = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "What happened to revenue?"},
        )
        assert turn.status_code == 200, turn.text
        message_id = turn.json()["message"]["id"]

        created = await client.post(
            "/api/v1/reports",
            json={"kind": "answer", "source_id": message_id},
        )
        assert created.status_code == 201, created.text
        report = created.json()
        assert report["status"] == "queued"
        assert report["kind"] == "answer"
        report_id = report["id"]

        await run_report(uuid.UUID(org_id), uuid.UUID(report_id))

        fetched = await client.get(f"/api/v1/reports/{report_id}")
        assert fetched.status_code == 200
        body = fetched.json()
        assert body["status"] == "succeeded"
        assert body["error"] is None
        assert body["title"].startswith("Answer — ")

        download = await client.get(f"/api/v1/reports/{report_id}/download")
        assert download.status_code == 200, download.text
        url = download.json()["url"]
        assert url.startswith("http://localhost:9090/")
        async with httpx.AsyncClient() as s3:
            pdf = await s3.get(url)
        assert pdf.status_code == 200
        assert pdf.content[:5] == b"%PDF-"
        assert len(pdf.content) > 1500

        listing = await client.get("/api/v1/reports")
        assert listing.status_code == 200
        assert any(item["id"] == report_id for item in listing.json())


async def test_comparison_and_extraction_reports(owner_session, storage_ready) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        org_id = uuid.UUID(session["organization"]["id"])
        doc_a, doc_b = uuid.uuid4(), uuid.uuid4()
        comparison = Comparison(
            org_id=org_id,
            document_ids=[doc_a, doc_b],
            aspects=["Revenue"],
            status="succeeded",
            result={
                "summary": "Both documents report revenue growth.",
                "rows": [
                    {
                        "aspect": "Revenue",
                        "values": [
                            {
                                "document_id": str(doc_a),
                                "document_title": "Financials 2025",
                                "value": "42 crore",
                                "quote": "Revenue increased.",
                                "page": 1,
                                "verified": True,
                            },
                            {
                                "document_id": str(doc_b),
                                "document_title": "Financials 2024",
                                "value": "40 crore",
                                "quote": "Revenue was stable.",
                                "page": 2,
                                "verified": False,
                            },
                        ],
                    }
                ],
            },
        )
        extraction = Extraction(
            org_id=org_id,
            name="Invoice fields",
            document_ids=[doc_a],
            schema={
                "type": "object",
                "properties": {"vendor": {"type": "string"}, "total": {"type": "number"}},
            },
            status="succeeded",
            result={
                "documents": [
                    {
                        "document_id": str(doc_a),
                        "document_title": "Invoice A",
                        "data": {"vendor": "Acme", "total": 100},
                        "error": None,
                    }
                ]
            },
        )
        owner_session.add_all([comparison, extraction])
        await owner_session.commit()

        for kind, source_id in (("comparison", comparison.id), ("extraction", extraction.id)):
            created = await client.post(
                "/api/v1/reports",
                json={"kind": kind, "source_id": str(source_id), "title": f"{kind} report"},
            )
            assert created.status_code == 201, created.text
            report_id = created.json()["id"]

            await run_report(org_id, uuid.UUID(report_id))
            fetched = await client.get(f"/api/v1/reports/{report_id}")
            body = fetched.json()
            assert body["status"] == "succeeded", body
            assert body["title"] == f"{kind} report"
            download = await client.get(f"/api/v1/reports/{report_id}/download")
            assert download.status_code == 200
            async with httpx.AsyncClient() as s3:
                pdf = await s3.get(download.json()["url"])
            assert pdf.status_code == 200
            assert pdf.content[:5] == b"%PDF-"


async def test_report_validation_and_not_ready(owner_session, storage_ready) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        org_id = uuid.UUID(session["organization"]["id"])
        pending = Comparison(
            org_id=org_id, document_ids=[uuid.uuid4(), uuid.uuid4()], status="queued"
        )
        owner_session.add(pending)
        await owner_session.commit()

        not_ready = await client.post(
            "/api/v1/reports",
            json={"kind": "comparison", "source_id": str(pending.id)},
        )
        assert not_ready.status_code == 409
        assert not_ready.json()["code"] == "not_ready"

        missing = await client.post(
            "/api/v1/reports",
            json={"kind": "extraction", "source_id": str(uuid.uuid4())},
        )
        assert missing.status_code == 404

        bad_kind = await client.post(
            "/api/v1/reports",
            json={"kind": "video", "source_id": str(uuid.uuid4())},
        )
        assert bad_kind.status_code == 422

"""End-to-end parsing: upload a real PDF, run ingestion, inspect pages."""

from __future__ import annotations

import hashlib
import io
import shutil
import uuid

import fitz
import httpx
import pytest
from app.main import app
from app.services.ingest import ingest_document
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]

PASSWORD = "CorrectHorse9attery"


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _text_pdf() -> bytes:
    document = fitz.open()
    bodies = [
        "ACME ADVISORY\n\n1. Financial Statements\n\nRevenue for the year "
        "increased by ten percent to 4.2 crore rupees across all operating "
        "segments, driven by higher advisory retainers and audit fees.",
        "2. Liabilities\n\nTrade payables decreased by three percent. The firm "
        "maintains a healthy current ratio and no long-term borrowings were "
        "outstanding at the reporting date.",
    ]
    for body in bodies:
        page = document.new_page()
        page.insert_textbox(fitz.Rect(72, 72, 540, 720), body, fontsize=11)
    data = document.tobytes()
    document.close()
    return data


def _image_pdf() -> bytes:
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (1200, 400), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=64)
    draw.text((60, 140), "INVOICE TOTAL 12345", fill="black", font=font)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")

    document = fitz.open()
    page = document.new_page(width=1200, height=400)
    page.insert_image(page.rect, stream=buffer.getvalue())
    data = document.tobytes()
    document.close()
    return data


async def _register(client: AsyncClient) -> dict:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"parse-{uuid.uuid4().hex[:10]}@example.com",
            "password": PASSWORD,
            "name": "Parse User",
            "org_name": "Parse Org",
        },
    )
    assert response.status_code == 201, response.text
    client.headers["x-csrf-token"] = client.cookies.get("id_csrf", "")
    return response.json()


async def _upload(client: AsyncClient, workspace_id: str, data: bytes) -> dict:
    digest = hashlib.sha256(data).hexdigest()
    intent = await client.post(
        f"/api/v1/workspaces/{workspace_id}/documents/upload-intent",
        json={
            "filename": "Financials.PDF",
            "content_type": "application/pdf",
            "size_bytes": len(data),
            "sha256": digest,
        },
    )
    assert intent.status_code == 201, intent.text
    payload = intent.json()
    async with httpx.AsyncClient() as s3:
        put = await s3.put(payload["upload_url"], content=data, headers=payload["headers"])
    assert put.status_code == 200, put.text
    commit = await client.post(
        f"/api/v1/documents/{payload['document_id']}/commit", json={"sha256": digest}
    )
    assert commit.status_code == 200, commit.text
    return payload


async def _workspace(client: AsyncClient, org_id: str) -> str:
    response = await client.get(f"/api/v1/organizations/{org_id}/workspaces")
    return str(response.json()[0]["id"])


async def test_text_pdf_is_parsed_and_idempotent(owner_session, storage_ready) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        org_id = session["organization"]["id"]
        workspace_id = await _workspace(client, org_id)
        uploaded = await _upload(client, workspace_id, _text_pdf())

    await ingest_document(uuid.UUID(uploaded["document_id"]), uuid.UUID(org_id))

    async with _client() as client:
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": session["user"]["email"], "password": PASSWORD},
        )
        assert login.status_code == 200

        document = await client.get(f"/api/v1/documents/{uploaded['document_id']}")
        assert document.status_code == 200
        assert document.json()["status"] == "parsed"
        assert document.json()["page_count"] == 2

        pages = await client.get(f"/api/v1/documents/{uploaded['document_id']}/pages")
        assert pages.status_code == 200
        body = pages.json()
        assert body["page_count"] == 2
        assert body["ocr_used"] is False
        assert "Revenue" in body["pages"][0]["text"]
        assert "Trade payables" in body["pages"][1]["text"]

        first_chunk_count = await owner_session.scalar(
            text("SELECT count(*) FROM chunks WHERE org_id = :org").bindparams(
                org=uuid.UUID(org_id)
            )
        )
        assert first_chunk_count and first_chunk_count > 0

    # Re-running ingestion replaces pages/chunks instead of duplicating them.
    await ingest_document(uuid.UUID(uploaded["document_id"]), uuid.UUID(org_id))

    second_chunk_count = await owner_session.scalar(
        text("SELECT count(*) FROM chunks WHERE org_id = :org").bindparams(org=uuid.UUID(org_id))
    )
    assert second_chunk_count == first_chunk_count

    async with _client() as client:
        await client.post(
            "/api/v1/auth/login",
            json={"email": session["user"]["email"], "password": PASSWORD},
        )
        pages = await client.get(f"/api/v1/documents/{uploaded['document_id']}/pages")
        assert len(pages.json()["pages"]) == 2


async def test_reprocess_requeues_document(owner_session, storage_ready, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        org_id = session["organization"]["id"]
        workspace_id = await _workspace(client, org_id)
        uploaded = await _upload(client, workspace_id, _text_pdf())

        calls: list[dict[str, object]] = []
        monkeypatch.setattr(
            "app.services.documents.enqueue_ingest",
            lambda **kwargs: calls.append(kwargs),
        )

        response = await client.post(f"/api/v1/documents/{uploaded['document_id']}/reprocess")
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "queued"
        assert calls
        assert str(calls[0]["document_id"]) == uploaded["document_id"]


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract not installed")
async def test_scanned_pdf_uses_ocr(owner_session, storage_ready) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        org_id = session["organization"]["id"]
        workspace_id = await _workspace(client, org_id)
        uploaded = await _upload(client, workspace_id, _image_pdf())

    await ingest_document(uuid.UUID(uploaded["document_id"]), uuid.UUID(org_id))

    async with _client() as client:
        await client.post(
            "/api/v1/auth/login",
            json={"email": session["user"]["email"], "password": PASSWORD},
        )
        pages = await client.get(f"/api/v1/documents/{uploaded['document_id']}/pages")
        assert pages.status_code == 200
        body = pages.json()
        assert body["ocr_used"] is True
        assert "INVOICE" in body["pages"][0]["text"].upper()

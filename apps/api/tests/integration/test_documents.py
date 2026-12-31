"""Document upload, library, quota and tenant-isolation flows."""

from __future__ import annotations

import hashlib
import uuid

import httpx
import pytest
from app.core.security import hash_password
from app.db.models.membership import Membership
from app.db.models.user import User
from app.main import app
from httpx import ASGITransport, AsyncClient

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]

PASSWORD = "CorrectHorse9attery"
PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n" * 20


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _csrf(client: AsyncClient) -> str:
    return client.cookies.get("id_csrf", "")


def _email(prefix: str = "doc") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


async def _register(client: AsyncClient, org_name: str = "Upload Org") -> dict:
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": _email(), "password": PASSWORD, "name": "Upload User", "org_name": org_name},
    )
    assert response.status_code == 201, response.text
    client.headers["x-csrf-token"] = client.cookies.get("id_csrf", "")
    return response.json()


async def _workspace(client: AsyncClient, org_id: str) -> str:
    response = await client.get(f"/api/v1/organizations/{org_id}/workspaces")
    assert response.status_code == 200, response.text
    workspaces = response.json()
    assert workspaces
    return str(workspaces[0]["id"])


async def _upload(client: AsyncClient, workspace_id: str, data: bytes) -> dict:
    digest = hashlib.sha256(data).hexdigest()
    intent = await client.post(
        f"/api/v1/workspaces/{workspace_id}/documents/upload-intent",
        json={
            "filename": "Balance Sheet 2025.PDF",
            "content_type": "application/pdf",
            "size_bytes": len(data),
            "sha256": digest,
        },
        headers={"x-csrf-token": _csrf(client)},
    )
    assert intent.status_code == 201, intent.text
    payload = intent.json()

    async with httpx.AsyncClient() as s3:
        put = await s3.put(payload["upload_url"], content=data, headers=payload["headers"])
    assert put.status_code == 200, put.text

    commit = await client.post(
        f"/api/v1/documents/{payload['document_id']}/commit",
        json={"sha256": digest},
        headers={"x-csrf-token": _csrf(client)},
    )
    assert commit.status_code == 200, commit.text
    return {**payload, "document": commit.json(), "sha256": digest}


async def test_upload_commit_list_download_delete(owner_session, storage_ready) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        org_id = session["organization"]["id"]
        workspace_id = await _workspace(client, org_id)

        uploaded = await _upload(client, workspace_id, PDF_BYTES)
        document = uploaded["document"]
        assert document["status"] == "queued"
        assert document["size_bytes"] == len(PDF_BYTES)

        listing = await client.get(f"/api/v1/workspaces/{workspace_id}/documents")
        assert listing.status_code == 200
        body = listing.json()
        assert body["total"] == 1
        assert body["items"][0]["id"] == uploaded["document_id"]

        duplicate = await client.post(
            f"/api/v1/workspaces/{workspace_id}/documents/upload-intent",
            json={
                "filename": "Copy.PDF",
                "content_type": "application/pdf",
                "size_bytes": len(PDF_BYTES),
                "sha256": uploaded["sha256"],
            },
        )
        assert duplicate.status_code == 409
        assert duplicate.json()["code"] == "duplicate_document"

        download = await client.get(f"/api/v1/documents/{uploaded['document_id']}/download-url")
        assert download.status_code == 200
        async with httpx.AsyncClient() as s3:
            fetched = await s3.get(download.json()["url"])
        assert fetched.status_code == 200
        assert fetched.content == PDF_BYTES

        usage = await client.get(f"/api/v1/organizations/{org_id}/storage")
        assert usage.status_code == 200
        assert usage.json()["used_bytes"] == len(PDF_BYTES)
        assert usage.json()["document_count"] == 1

        deleted = await client.delete(
            f"/api/v1/documents/{uploaded['document_id']}",
            headers={"x-csrf-token": _csrf(client)},
        )
        assert deleted.status_code == 204
        after = await client.get(f"/api/v1/workspaces/{workspace_id}/documents")
        assert after.json()["total"] == 0


async def test_upload_validation(owner_session, storage_ready) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        org_id = session["organization"]["id"]
        workspace_id = await _workspace(client, org_id)
        digest = hashlib.sha256(PDF_BYTES).hexdigest()

        too_large = await client.post(
            f"/api/v1/workspaces/{workspace_id}/documents/upload-intent",
            json={
                "filename": "Huge.PDF",
                "content_type": "application/pdf",
                "size_bytes": 500 * 1024 * 1024,
                "sha256": digest,
            },
        )
        assert too_large.status_code == 413
        assert too_large.json()["code"] == "file_too_large"

        wrong_type = await client.post(
            f"/api/v1/workspaces/{workspace_id}/documents/upload-intent",
            json={
                "filename": "Notes.txt",
                "content_type": "text/plain",
                "size_bytes": 10,
                "sha256": digest,
            },
        )
        assert wrong_type.status_code == 422


async def test_rbac_and_cross_tenant(owner_session, storage_ready) -> None:  # type: ignore[no-untyped-def]
    async with _client() as owner_client:
        owner = await _register(owner_client, "RBAC Org")
        org_id = owner["organization"]["id"]
        workspace_id = await _workspace(owner_client, org_id)
        uploaded = await _upload(owner_client, workspace_id, PDF_BYTES)

        member_email = _email("member")
        member = User(
            email=member_email,
            name="Member User",
            password_hash=hash_password(PASSWORD),
            status="active",
        )
        owner_session.add(member)
        await owner_session.flush()
        owner_session.add(Membership(org_id=uuid.UUID(org_id), user_id=member.id, role="member"))
        await owner_session.commit()

        async with _client() as member_client:
            login = await member_client.post(
                "/api/v1/auth/login", json={"email": member_email, "password": PASSWORD}
            )
            assert login.status_code == 200
            member_client.headers["x-csrf-token"] = member_client.cookies.get("id_csrf", "")

            listing = await member_client.get(f"/api/v1/workspaces/{workspace_id}/documents")
            assert listing.status_code == 200

            forbidden_delete = await member_client.delete(
                f"/api/v1/documents/{uploaded['document_id']}"
            )
            assert forbidden_delete.status_code == 403

            forbidden_workspace = await member_client.post(
                f"/api/v1/organizations/{org_id}/workspaces", json={"name": "Nope"}
            )
            assert forbidden_workspace.status_code == 403

        async with _client() as other_client:
            await _register(other_client, "Other Org")
            cross = await other_client.get(f"/api/v1/documents/{uploaded['document_id']}")
            assert cross.status_code == 404


async def test_storage_quota_enforced(owner_session, storage_ready) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client, "Quota Org")
        org_id = session["organization"]["id"]
        workspace_id = await _workspace(client, org_id)

        from app.db.models.usage import Subscription
        from sqlalchemy import update as sa_update

        await owner_session.execute(
            sa_update(Subscription)
            .where(Subscription.org_id == uuid.UUID(org_id))
            .values(limits={"storage_bytes": 100})
        )
        await owner_session.commit()

        digest = hashlib.sha256(PDF_BYTES).hexdigest()
        intent = await client.post(
            f"/api/v1/workspaces/{workspace_id}/documents/upload-intent",
            json={
                "filename": "Over quota.PDF",
                "content_type": "application/pdf",
                "size_bytes": len(PDF_BYTES),
                "sha256": digest,
            },
            headers={"x-csrf-token": _csrf(client)},
        )
        assert intent.status_code == 413
        assert intent.json()["code"] == "storage_quota_exceeded"

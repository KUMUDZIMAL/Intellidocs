"""Usage metering, quota enforcement, plan changes and audit logs."""

from __future__ import annotations

import uuid

import pytest
from app.core.security import hash_password
from app.db.models.membership import Membership
from app.db.models.user import User
from sqlalchemy import text
from tests.integration.test_chat import _fake_dependencies, _seed_document
from tests.integration.test_ingest import _client, _register, _workspace
from tests.integration.test_search import _prepared

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]


def _csrf(client) -> str:  # type: ignore[no-untyped-def]
    return client.cookies.get("id_csrf", "")


async def test_usage_plan_change_and_audit_logs(owner_session) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        org_id = session["organization"]["id"]

        usage = await client.get(f"/api/v1/organizations/{org_id}/usage")
        assert usage.status_code == 200, usage.text
        body = usage.json()
        assert body["plan"] == "free"
        assert body["tokens_limit"] == 100_000
        assert body["pages_limit"] == 200
        assert body["storage_limit_bytes"] == 2 * 1024**3
        assert body["tokens_used"] == 0
        assert body["queries_used"] == 0

        subscription = await client.get(f"/api/v1/organizations/{org_id}/subscription")
        assert subscription.status_code == 200
        assert subscription.json()["plan"] == "free"
        assert subscription.json()["can_change_plan"] is True

        changed = await client.post(
            f"/api/v1/organizations/{org_id}/subscription/plan",
            json={"plan": "team"},
        )
        assert changed.status_code == 200, changed.text
        assert changed.json()["plan"] == "team"
        assert changed.json()["limits"]["pages"] == 5000
        assert changed.json()["limits"]["tokens"] == 2_000_000

        usage_after = await client.get(f"/api/v1/organizations/{org_id}/usage")
        assert usage_after.json()["plan"] == "team"
        assert usage_after.json()["pages_limit"] == 5000

        logs = await client.get(f"/api/v1/organizations/{org_id}/audit-logs?limit=20")
        assert logs.status_code == 200, logs.text
        actions = {row["action"] for row in logs.json()}
        assert "billing.plan_changed" in actions
        assert "auth.register" in actions

        member_email = f"member-{uuid.uuid4().hex[:8]}@example.com"
        member = User(
            email=member_email,
            name="Member",
            password_hash=hash_password("CorrectHorse9attery"),
            status="active",
        )
        owner_session.add(member)
        await owner_session.flush()
        owner_session.add(Membership(org_id=uuid.UUID(org_id), user_id=member.id, role="member"))
        await owner_session.commit()

        async with _client() as member_client:
            login = await member_client.post(
                "/api/v1/auth/login",
                json={"email": member_email, "password": "CorrectHorse9attery"},
            )
            assert login.status_code == 200
            member_client.headers["x-csrf-token"] = _csrf(member_client)

            assert (
                await member_client.get(f"/api/v1/organizations/{org_id}/usage")
            ).status_code == 200
            forbidden_change = await member_client.post(
                f"/api/v1/organizations/{org_id}/subscription/plan",
                json={"plan": "free"},
            )
            assert forbidden_change.status_code == 403
            forbidden_audit = await member_client.get(f"/api/v1/organizations/{org_id}/audit-logs")
            assert forbidden_audit.status_code == 403


async def test_metering_from_ingestion_and_search(
    owner_session, storage_ready, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        context = await _prepared(client, monkeypatch)
        search = await client.post(
            f"/api/v1/workspaces/{context['workspace_id']}/search",
            json={"query": "revenue"},
        )
        assert search.status_code == 200, search.text

        usage = await client.get(f"/api/v1/organizations/{context['org_id']}/usage")
        assert usage.status_code == 200
        body = usage.json()
        assert body["pages_used"] == 2
        assert body["queries_used"] >= 1
        assert body["embedding_tokens_used"] > 0
        assert body["storage_used_bytes"] > 0


async def test_chat_meters_tokens_and_blocks_at_quota(owner_session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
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

        first = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "What happened to revenue?"},
        )
        assert first.status_code == 200, first.text

        usage = (await client.get(f"/api/v1/organizations/{org_id}/usage")).json()
        assert usage["tokens_used"] > 0
        assert usage["queries_used"] == 1

        await owner_session.execute(
            text(
                "UPDATE subscriptions SET limits = CAST(:limits AS jsonb) WHERE org_id = :org"
            ).bindparams(
                limits='{"pages": 200, "tokens": 0, "storage_bytes": 2147483648}',
                org=uuid.UUID(org_id),
            )
        )
        await owner_session.commit()

        blocked = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"content": "One more question?"},
        )
        assert blocked.status_code == 402, blocked.text
        assert blocked.json()["code"] == "quota_exceeded"

        detail = await client.get(f"/api/v1/conversations/{conversation_id}")
        roles = [message["role"] for message in detail.json()["messages"]]
        assert roles == ["user", "assistant"]

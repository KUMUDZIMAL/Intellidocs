"""Organization, workspace, invitation and member-role flows."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from app.db.models.invitation import Invitation
from app.main import app
from httpx import ASGITransport, AsyncClient

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]

PASSWORD = "CorrectHorse9attery"


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _email(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


async def _register(client: AsyncClient, org_name: str) -> dict:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": _email("org"),
            "password": PASSWORD,
            "name": "Org User",
            "org_name": org_name,
        },
    )
    assert response.status_code == 201, response.text
    client.headers["x-csrf-token"] = client.cookies.get("id_csrf", "")
    return response.json()


def _csrf(client: AsyncClient) -> str:
    return client.cookies.get("id_csrf", "")


async def test_workspace_lifecycle(owner_session) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client, "Workspace Org")
        org_id = session["organization"]["id"]

        created = await client.post(
            f"/api/v1/organizations/{org_id}/workspaces", json={"name": "Contracts"}
        )
        assert created.status_code == 201, created.text

        duplicate = await client.post(
            f"/api/v1/organizations/{org_id}/workspaces", json={"name": "Contracts"}
        )
        assert duplicate.status_code == 409

        listed = await client.get(f"/api/v1/organizations/{org_id}/workspaces")
        names = {workspace["name"] for workspace in listed.json()}
        assert names == {"General", "Contracts"}


async def test_invitation_accept_and_roles(owner_session) -> None:  # type: ignore[no-untyped-def]
    owner_email = _email("owner")
    member_email = _email("invitee")

    async with _client() as owner_client:
        registered = await owner_client.post(
            "/api/v1/auth/register",
            json={
                "email": owner_email,
                "password": PASSWORD,
                "name": "Owner",
                "org_name": "Invite Org",
            },
        )
        assert registered.status_code == 201
        org_id = uuid.UUID(registered.json()["organization"]["id"])
        owner_user_id = uuid.UUID(registered.json()["user"]["id"])

        token = "invitation-token-" + uuid.uuid4().hex
        owner_session.add(
            Invitation(
                org_id=org_id,
                email=member_email,
                token_hash=hashlib.sha256(token.encode()).hexdigest(),
                role="member",
                expires_at=datetime.now(UTC) + timedelta(days=1),
                invited_by=owner_user_id,
            )
        )
        await owner_session.commit()

        async with _client() as member_client:
            joined = await member_client.post(
                "/api/v1/auth/register",
                json={
                    "email": member_email,
                    "password": PASSWORD,
                    "name": "Invitee",
                    "org_name": "Invitee Personal",
                },
            )
            assert joined.status_code == 201
            member_id = joined.json()["user"]["id"]

            accepted = await member_client.post(
                "/api/v1/invitations/accept",
                json={"token": token},
                headers={"x-csrf-token": _csrf(member_client)},
            )
            assert accepted.status_code == 200, accepted.text

            # Admin promotes the member to admin.
            promoted = await owner_client.patch(
                f"/api/v1/organizations/{org_id}/members/{member_id}",
                json={"role": "admin"},
                headers={"x-csrf-token": _csrf(owner_client)},
            )
            assert promoted.status_code == 200, promoted.text
            assert promoted.json()["role"] == "admin"

            # Switch into the shared org picks up the new role.
            switched = await member_client.post(
                "/api/v1/auth/switch-org",
                json={"org_id": str(org_id)},
                headers={"x-csrf-token": _csrf(member_client)},
            )
            assert switched.status_code == 200
            assert switched.json()["organization"]["id"] == str(org_id)

            members = await member_client.get(f"/api/v1/organizations/{org_id}/members")
            assert members.status_code == 200
            assert {member["email"] for member in members.json()} == {
                owner_email,
                member_email,
            }

            # Members cannot promote themselves or others.
            forbidden = await member_client.patch(
                f"/api/v1/organizations/{org_id}/members/{owner_user_id}",
                json={"role": "member"},
                headers={"x-csrf-token": _csrf(member_client)},
            )
            assert forbidden.status_code == 403

        removed = await owner_client.delete(
            f"/api/v1/organizations/{org_id}/members/{member_id}",
            headers={"x-csrf-token": _csrf(owner_client)},
        )
        assert removed.status_code == 204

        remaining = await owner_client.get(f"/api/v1/organizations/{org_id}/members")
        assert [member["email"] for member in remaining.json()] == [owner_email]


async def test_member_cannot_invite(owner_session) -> None:  # type: ignore[no-untyped-def]
    from app.core.security import hash_password
    from app.db.models.membership import Membership
    from app.db.models.user import User

    member_email = _email("plain")
    async with _client() as owner_client:
        registered = await _register(owner_client, "Plain Org")
        org_id = uuid.UUID(registered["organization"]["id"])

        member = User(
            email=member_email,
            name="Plain Member",
            password_hash=hash_password(PASSWORD),
            status="active",
        )
        owner_session.add(member)
        await owner_session.flush()
        owner_session.add(Membership(org_id=org_id, user_id=member.id, role="member"))
        await owner_session.commit()

        async with _client() as member_client:
            login = await member_client.post(
                "/api/v1/auth/login", json={"email": member_email, "password": PASSWORD}
            )
            assert login.status_code == 200

            invite = await member_client.post(
                f"/api/v1/organizations/{org_id}/invitations",
                json={"email": _email("new"), "role": "member"},
                headers={"x-csrf-token": _csrf(member_client)},
            )
            assert invite.status_code == 403

            members = await member_client.get(f"/api/v1/organizations/{org_id}/members")
            assert members.status_code == 200


async def test_owner_invites_by_email(owner_session) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        registered = await _register(client, "Email Org")
        org_id = registered["organization"]["id"]
        target = _email("target")

        invited = await client.post(
            f"/api/v1/organizations/{org_id}/invitations",
            json={"email": target, "role": "member"},
            headers={"x-csrf-token": _csrf(client)},
        )
        assert invited.status_code == 201, invited.text
        assert invited.json()["email"] == target

        pending = await client.get(f"/api/v1/organizations/{org_id}/invitations")
        assert [row["email"] for row in pending.json()] == [target]

        invitation_id = invited.json()["id"]
        revoked = await client.delete(
            f"/api/v1/organizations/{org_id}/invitations/{invitation_id}",
            headers={"x-csrf-token": _csrf(client)},
        )
        assert revoked.status_code == 204
        assert (await client.get(f"/api/v1/organizations/{org_id}/invitations")).json() == []

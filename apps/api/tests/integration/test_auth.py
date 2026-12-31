"""End-to-end auth flows against the real database and Redis."""

from __future__ import annotations

import uuid

import pytest
from app.core.security import create_purpose_token
from app.db.models.user import User
from app.main import app
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker
from tests.conftest import APP_URL

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]

PASSWORD = "CorrectHorse9attery"


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _email() -> str:
    return f"user-{uuid.uuid4().hex[:10]}@example.com"


async def test_register_login_me_refresh_logout(owner_session) -> None:  # type: ignore[no-untyped-def]
    email = _email()
    async with _client() as client:
        register = await client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": PASSWORD,
                "name": "Test User",
                "org_name": "Test Org",
            },
        )
        assert register.status_code == 201, register.text
        body = register.json()
        assert body["user"]["email"] == email
        assert body["organization"]["slug"]
        assert body["memberships"][0]["role"] == "owner"
        assert body["access_token"]
        assert client.cookies.get("id_access")
        assert client.cookies.get("id_csrf")

        me = await client.get("/api/v1/auth/me")
        assert me.status_code == 200
        assert me.json()["user"]["email"] == email

        # Password login issues a fresh session.
        await client.post(
            "/api/v1/auth/logout", headers={"x-csrf-token": client.cookies["id_csrf"]}
        )
        login = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
        assert login.status_code == 200, login.text
        first_refresh = client.cookies.get("id_refresh")

        refreshed = await client.post("/api/v1/auth/refresh", json={})
        assert refreshed.status_code == 200
        second_refresh = client.cookies.get("id_refresh")
        assert first_refresh and second_refresh and first_refresh != second_refresh

        stale = await client.post("/api/v1/auth/refresh", json={"refresh_token": first_refresh})
        assert stale.status_code == 401

        logout = await client.post(
            "/api/v1/auth/logout", headers={"x-csrf-token": client.cookies.get("id_csrf", "")}
        )
        assert logout.status_code == 204
        assert client.cookies.get("id_access") is None
        assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_register_rejects_duplicates_and_weak_passwords(owner_session) -> None:  # type: ignore[no-untyped-def]
    email = _email()
    async with _client() as client:
        weak = await client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "short", "name": "Test", "org_name": "Org"},
        )
        assert weak.status_code == 422
        assert weak.json()["code"] == "weak_password"

        first = await client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": PASSWORD, "name": "Test", "org_name": "Org"},
        )
        assert first.status_code == 201

        duplicate = await client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": PASSWORD, "name": "Test", "org_name": "Org2"},
        )
        assert duplicate.status_code == 409


async def test_login_failures(owner_session) -> None:  # type: ignore[no-untyped-def]
    email = _email()
    async with _client() as client:
        await client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": PASSWORD, "name": "Test", "org_name": "Org"},
        )
        bad = await client.post(
            "/api/v1/auth/login", json={"email": email, "password": "NotThePassword1"}
        )
        assert bad.status_code == 401
        assert bad.headers["content-type"].startswith("application/problem+json")

        unknown = await client.post(
            "/api/v1/auth/login", json={"email": _email(), "password": PASSWORD}
        )
        assert unknown.status_code == 401


async def test_email_verification_and_password_reset(owner_session) -> None:  # type: ignore[no-untyped-def]
    email = _email()
    async with _client() as client:
        await client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": PASSWORD, "name": "Test", "org_name": "Org"},
        )

        user = await owner_session.scalar(select(User).where(User.email == email))
        assert user is not None

        verify_token = create_purpose_token(user_id=user.id, purpose="verify_email", ttl=600)
        verified = await client.post("/api/v1/auth/verify-email", json={"token": verify_token})
        assert verified.status_code == 200

        replay = await client.post("/api/v1/auth/verify-email", json={"token": verify_token})
        assert replay.status_code == 400

        reset_token = create_purpose_token(user_id=user.id, purpose="password_reset", ttl=600)
        new_password = "BrandNewPassw0rd"
        confirm = await client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": reset_token, "new_password": new_password},
        )
        assert confirm.status_code == 200

        await owner_session.refresh(user)
        assert user.email_verified_at is not None

        login = await client.post(
            "/api/v1/auth/login", json={"email": email, "password": new_password}
        )
        assert login.status_code == 200


async def test_switch_org_and_member_isolation(owner_session) -> None:  # type: ignore[no-untyped-def]
    email = _email()
    async with _client() as client:
        registered = await client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": PASSWORD, "name": "Test", "org_name": "Primary"},
        )
        assert registered.status_code == 201
        primary_org = registered.json()["organization"]["id"]

        user = await owner_session.scalar(select(User).where(User.email == email))
        assert user is not None
        second_org = uuid.uuid4()
        await owner_session.execute(
            text("INSERT INTO organizations (id, name, slug) VALUES (:id, 'Second', 'second')"),
            {"id": second_org},
        )
        await owner_session.execute(
            text(
                "INSERT INTO memberships (id, org_id, user_id, role) "
                "VALUES (:id, :org, :user, 'admin')"
            ),
            {"id": uuid.uuid4(), "org": second_org, "user": user.id},
        )
        await owner_session.commit()

        switched = await client.post(
            "/api/v1/auth/switch-org",
            json={"org_id": str(second_org)},
            headers={"x-csrf-token": client.cookies.get("id_csrf", "")},
        )
        assert switched.status_code == 200, switched.text
        assert switched.json()["organization"]["id"] == str(second_org)

        me = await client.get("/api/v1/auth/me")
        names = {m["org_name"] for m in me.json()["memberships"]}
        assert names == {"Primary", "Second"}

        forbidden = await client.post(
            "/api/v1/auth/switch-org",
            json={"org_id": str(uuid.uuid4())},
            headers={"x-csrf-token": client.cookies.get("id_csrf", "")},
        )
        assert forbidden.status_code == 403
        assert primary_org


async def test_me_requires_session(owner_session) -> None:  # type: ignore[no-untyped-def]
    assert APP_URL
    async with _client() as client:
        response = await client.get("/api/v1/auth/me")
        assert response.status_code == 401
        assert response.json()["code"] == "not_authenticated"

    factory = async_sessionmaker  # keep import used for type checkers
    assert factory is not None

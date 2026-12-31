"""Google OAuth 2.0 (OpenID Connect) sign-in.

Optional: endpoints return 503 until GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET are set.
"""

from __future__ import annotations

import secrets
from typing import Annotated
from urllib.parse import urlencode

import httpx
import structlog
from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.cookies import set_auth_cookies
from app.core.config import Settings, get_settings
from app.core.deps import get_session
from app.core.errors import AppError
from app.core.redis import get_redis
from app.db.enums import OrgRole
from app.services import auth as auth_service

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/auth/google", tags=["auth"])

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
STATE_PREFIX = "oauth:google:"
STATE_TTL = 600

SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def _config(settings: Settings) -> tuple[str, str, str]:
    if not settings.google_client_id or not settings.google_client_secret:
        raise AppError(
            status_code=503,
            title="Google sign-in unavailable",
            detail="GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are not configured",
            code="google_not_configured",
        )
    return (
        settings.google_client_id,
        settings.google_client_secret,
        settings.google_redirect_uri,
    )


@router.get("/start", summary="Begin Google OAuth", response_class=RedirectResponse)
async def google_start(settings: SettingsDep) -> RedirectResponse:
    client_id, _, redirect_uri = _config(settings)
    state = secrets.token_urlsafe(24)
    await get_redis().set(f"{STATE_PREFIX}{state}", "1", ex=STATE_TTL)
    query = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "access_type": "offline",
            "prompt": "select_account",
        }
    )
    return RedirectResponse(f"{AUTH_URL}?{query}", status_code=302)


@router.get("/callback", summary="Complete Google OAuth", response_class=RedirectResponse)
async def google_callback(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    if error:
        raise AppError(
            status_code=400,
            title="Google sign-in cancelled",
            detail=error,
            code="google_cancelled",
        )
    if not code or not state:
        raise AppError(status_code=400, title="Invalid OAuth callback", code="google_bad_callback")

    state_key = f"{STATE_PREFIX}{state}"
    if not await get_redis().getdel(state_key):
        raise AppError(status_code=400, title="Invalid OAuth state", code="google_bad_state")

    client_id, client_secret, redirect_uri = _config(settings)
    async with httpx.AsyncClient(timeout=10) as client:
        token_response = await client.post(
            TOKEN_URL,
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if token_response.status_code != 200:
            logger.info("google_token_exchange_failed", status=token_response.status_code)
            raise AppError(
                status_code=401, title="Google sign-in failed", code="google_token_failed"
            )
        access_token = token_response.json().get("access_token")
        userinfo = await client.get(
            USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"}
        )
        if userinfo.status_code != 200:
            raise AppError(
                status_code=401, title="Google sign-in failed", code="google_userinfo_failed"
            )
        profile = userinfo.json()

    email = profile.get("email")
    if not email or not profile.get("email_verified"):
        raise AppError(
            status_code=401,
            title="Google email not verified",
            detail="Use a verified Google account",
            code="google_email_unverified",
        )

    user, organization = await auth_service.provision_google_user(
        session,
        email=str(email),
        name=str(profile.get("name") or ""),
        subject=str(profile.get("sub") or ""),
    )
    envelope = await auth_service.issue_session(
        user_id=user.id, org_id=organization.id, role=OrgRole.OWNER.value
    )
    redirect = RedirectResponse(f"{settings.app_base_url}/dashboard", status_code=303)
    set_auth_cookies(
        redirect,
        access_token=envelope.access_token,
        refresh_token=envelope.refresh_token,
        csrf_token=envelope.csrf_token,
        settings=settings,
    )
    logger.info(
        "google_signin", user_id=str(user.id), ip=request.client.host if request.client else None
    )
    return redirect

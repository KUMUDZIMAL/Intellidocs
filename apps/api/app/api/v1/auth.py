"""Authentication routes."""

from __future__ import annotations

import uuid
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.cookies import REFRESH_COOKIE, clear_auth_cookies, set_auth_cookies
from app.auth.deps import PrincipalDep, csrf_protect
from app.auth.rate_limit import enforce_rate_limit
from app.core.config import Settings, get_settings
from app.core.deps import get_session
from app.core.errors import AppError
from app.core.security import decode_token
from app.db.enums import OrgRole
from app.db.models.user import User
from app.schemas.auth import (
    AuthSessionResponse,
    LoginRequest,
    MeResponse,
    OkResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    RefreshRequest,
    RegisterRequest,
    SwitchOrgRequest,
    VerifyEmailRequest,
)
from app.services import auth as auth_service

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _set_cookies(
    response: Response, envelope: auth_service.SessionEnvelope, settings: Settings
) -> None:
    set_auth_cookies(
        response,
        access_token=envelope.access_token,
        refresh_token=envelope.refresh_token,
        csrf_token=envelope.csrf_token,
        settings=settings,
    )


@router.post(
    "/register",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account, organization and owner membership",
)
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> AuthSessionResponse:
    await enforce_rate_limit(
        bucket="auth:register",
        identifier=_client_ip(request),
        limit=settings.auth_register_rate_limit,
        window_seconds=settings.auth_register_rate_window,
    )
    user, organization = await auth_service.register(session, body)
    envelope = await auth_service.issue_session(
        user_id=user.id, org_id=organization.id, role=OrgRole.OWNER.value
    )
    _set_cookies(response, envelope, settings)
    return await auth_service.auth_session_response(
        session, user=user, organization=organization, envelope=envelope
    )


@router.post("/login", response_model=AuthSessionResponse, summary="Email/password login")
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> AuthSessionResponse:
    await enforce_rate_limit(
        bucket="auth:login",
        identifier=f"{_client_ip(request)}:{str(body.email).lower()}",
        limit=settings.auth_login_rate_limit,
        window_seconds=settings.auth_login_rate_window,
    )
    user, organization, envelope = await auth_service.login(
        session,
        email=str(body.email),
        password=body.password,
        org_id=body.org_id,
        ip=_client_ip(request),
    )
    _set_cookies(response, envelope, settings)
    return await auth_service.auth_session_response(
        session, user=user, organization=organization, envelope=envelope
    )


@router.post(
    "/refresh",
    response_model=AuthSessionResponse,
    summary="Rotate the refresh session and issue a new access token",
)
async def refresh(
    body: RefreshRequest,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> AuthSessionResponse:
    token = body.refresh_token or request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise AppError(
            status_code=401,
            title="Missing refresh token",
            detail="Sign in again",
            code="no_refresh_token",
        )
    user, organization, envelope = await auth_service.rotate_session(session, token)
    _set_cookies(response, envelope, settings)
    return await auth_service.auth_session_response(
        session, user=user, organization=organization, envelope=envelope
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(csrf_protect)],
    summary="Revoke the current refresh session",
)
async def logout(
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> Response:
    refresh_token = request.cookies.get(REFRESH_COOKIE)
    if refresh_token:
        try:
            claims = decode_token(refresh_token, expected_type="refresh")
            await auth_service.logout(
                session,
                uuid.UUID(str(claims["sub"])),
                str(claims["sid"]),
            )
        except AppError:
            logger.info("auth_logout_stale_token")
    clear_auth_cookies(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=MeResponse, summary="Current user and memberships")
async def me(
    principal: PrincipalDep,
    session: SessionDep,
) -> MeResponse:
    return await auth_service.load_me(session, principal.user_id, principal.org_id)


@router.post(
    "/switch-org",
    response_model=AuthSessionResponse,
    dependencies=[Depends(csrf_protect)],
    summary="Switch tenant and reissue the session",
)
async def switch_org(
    body: SwitchOrgRequest,
    response: Response,
    principal: PrincipalDep,
    session: SessionDep,
    settings: SettingsDep,
) -> AuthSessionResponse:
    organization, envelope = await auth_service.switch_org(
        session,
        user_id=principal.user_id,
        current_session_id=principal.session_id,
        new_org_id=body.org_id,
    )
    user = await session.get(User, principal.user_id)
    if user is None:
        raise AppError(status_code=401, title="Account missing", code="account_missing")
    _set_cookies(response, envelope, settings)
    return await auth_service.auth_session_response(
        session, user=user, organization=organization, envelope=envelope
    )


@router.post("/verify-email", response_model=OkResponse, summary="Confirm an email address")
async def verify_email(
    body: VerifyEmailRequest,
    session: SessionDep,
) -> OkResponse:
    await auth_service.verify_email(session, body.token)
    return OkResponse()


@router.post(
    "/password-reset/request",
    response_model=OkResponse,
    summary="Email a password reset link (no account enumeration)",
)
async def request_password_reset(
    body: PasswordResetRequest,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
) -> OkResponse:
    await enforce_rate_limit(
        bucket="auth:reset",
        identifier=_client_ip(request),
        limit=settings.auth_register_rate_limit,
        window_seconds=settings.auth_register_rate_window,
    )
    await auth_service.request_password_reset(session, str(body.email))
    return OkResponse()


@router.post(
    "/password-reset/confirm",
    response_model=OkResponse,
    summary="Consume a reset token and change the password",
)
async def confirm_password_reset(
    body: PasswordResetConfirm,
    session: SessionDep,
) -> OkResponse:
    await auth_service.confirm_password_reset(session, body.token, body.new_password)
    return OkResponse()

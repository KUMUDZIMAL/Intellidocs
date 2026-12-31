"""httpOnly cookie helpers for browser sessions."""

from __future__ import annotations

from app.core.config import Settings
from fastapi import Response

ACCESS_COOKIE = "id_access"
REFRESH_COOKIE = "id_refresh"
CSRF_COOKIE = "id_csrf"


def refresh_cookie_path(settings: Settings) -> str:
    return f"{settings.api_prefix}/auth"


def set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str | None,
    csrf_token: str,
    settings: Settings,
) -> None:
    response.set_cookie(
        ACCESS_COOKIE,
        access_token,
        max_age=settings.access_token_ttl,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        domain=settings.cookie_domain,
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token,
        max_age=settings.refresh_token_ttl,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        domain=settings.cookie_domain,
        path="/",
    )
    if refresh_token is not None:
        response.set_cookie(
            REFRESH_COOKIE,
            refresh_token,
            max_age=settings.refresh_token_ttl,
            httponly=True,
            secure=settings.cookie_secure,
            samesite="lax",
            domain=settings.cookie_domain,
            path=refresh_cookie_path(settings),
        )


def clear_auth_cookies(response: Response, settings: Settings) -> None:
    for name, path in (
        (ACCESS_COOKIE, "/"),
        (CSRF_COOKIE, "/"),
        (REFRESH_COOKIE, refresh_cookie_path(settings)),
    ):
        response.delete_cookie(
            name,
            path=path,
            domain=settings.cookie_domain,
            secure=settings.cookie_secure,
            httponly=name != CSRF_COOKIE,
            samesite="lax",
        )

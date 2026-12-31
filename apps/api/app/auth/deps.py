"""Authentication dependencies: bearer/cookie principal and CSRF checks."""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from typing import Annotated

from app.auth.cookies import CSRF_COOKIE
from app.auth.sessions import session_is_active
from app.core.errors import AppError
from app.core.security import AuthError, PermissionDenied, decode_token
from app.db.enums import OrgRole
from fastapi import Depends, Request

ROLE_RANK: dict[str, int] = {
    OrgRole.MEMBER.value: 1,
    OrgRole.ADMIN.value: 2,
    OrgRole.OWNER.value: 3,
}


@dataclass(slots=True)
class Principal:
    user_id: uuid.UUID
    org_id: uuid.UUID
    role: str
    session_id: str
    via_cookie: bool


def _extract_token(request: Request) -> tuple[str | None, bool]:
    authorization = request.headers.get("authorization")
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip(), False
    cookie = request.cookies.get("id_access")
    if cookie:
        return cookie, True
    return None, False


async def get_principal(request: Request) -> Principal:
    token, via_cookie = _extract_token(request)
    if not token:
        raise AuthError(detail="Missing access token")

    claims = decode_token(token, expected_type="access")
    session_id = str(claims.get("sid") or "")
    if not session_id or not await session_is_active(session_id):
        raise AuthError("Session revoked", "Sign in again")

    try:
        role = str(claims["role"])
        if role not in ROLE_RANK:
            raise ValueError(role)
        return Principal(
            user_id=uuid.UUID(str(claims["sub"])),
            org_id=uuid.UUID(str(claims["org"])),
            role=role,
            session_id=session_id,
            via_cookie=via_cookie,
        )
    except (KeyError, ValueError) as exc:
        raise AuthError("Invalid token", "Malformed claims") from exc


PrincipalDep = Annotated[Principal, Depends(get_principal)]


def require_min_role(principal: Principal, minimum: OrgRole) -> None:
    if ROLE_RANK[principal.role] < ROLE_RANK[minimum.value]:
        raise PermissionDenied(f"Requires {minimum.value} role")


async def csrf_protect(request: Request) -> None:
    """Double-submit CSRF check for cookie-authenticated mutations."""
    if request.headers.get("authorization"):
        return
    cookie = request.cookies.get(CSRF_COOKIE)
    header = request.headers.get("x-csrf-token")
    if not cookie or not header or not secrets.compare_digest(cookie, header):
        raise AppError(
            status_code=403,
            title="CSRF check failed",
            detail="Missing or mismatched CSRF token",
            code="csrf_failed",
        )


def require_roles(principal: Principal, *roles: OrgRole) -> None:
    allowed = {role.value for role in roles}
    if principal.role not in allowed:
        raise PermissionDenied(f"Requires one of: {', '.join(sorted(allowed))}")

"""Authentication service: registration, sessions, verification and resets."""

from __future__ import annotations

import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import structlog
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from uuid6 import uuid7

from app.auth.audit import record_audit
from app.auth.email import send_email
from app.auth.sessions import (
    consume_purpose_token,
    load_session,
    revoke_all_sessions,
    revoke_session,
    save_session,
    session_is_active,
)
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    AuthError,
    create_access_token,
    create_purpose_token,
    create_refresh_token,
    decode_purpose_token,
    decode_token,
    hash_password,
    password_problems,
    session_record,
    verify_password,
)
from app.db.enums import OrgRole, PlanTier, SubscriptionStatus, UserStatus
from app.db.models.membership import Membership
from app.db.models.organization import Organization
from app.db.models.usage import Subscription
from app.db.models.user import User
from app.db.models.workspace import Workspace
from app.db.tenant import (
    set_tenant,
    set_user_context,
    tenant_transaction,
    user_transaction,
)
from app.schemas.auth import (
    AuthSessionResponse,
    MembershipSummary,
    MeResponse,
    OrganizationSummary,
    RegisterRequest,
    UserSummary,
)
from app.services.usage import PLAN_LIMITS

logger = structlog.get_logger(__name__)

_SLUG_STRIP = re.compile(r"[^a-z0-9]+")


@dataclass(slots=True)
class SessionEnvelope:
    access_token: str
    refresh_token: str
    csrf_token: str
    expires_in: int


def _slug(name: str) -> str:
    base = _SLUG_STRIP.sub("-", name.lower()).strip("-")[:60] or "workspace"
    return f"{base}-{uuid.uuid4().hex[:6]}"


def _normalise_email(email: str) -> str:
    return email.strip().lower()


def user_summary(user: User) -> UserSummary:
    return UserSummary(
        id=user.id,
        email=user.email,
        name=user.name,
        status=user.status,
        email_verified=user.email_verified_at is not None,
    )


def org_summary(org: Organization) -> OrganizationSummary:
    return OrganizationSummary(id=org.id, name=org.name, slug=org.slug, plan=org.plan)


def _membership_summaries(
    rows: list[tuple[Membership, Organization]],
) -> list[MembershipSummary]:
    return [
        MembershipSummary(
            org_id=org.id,
            org_name=org.name,
            org_slug=org.slug,
            role=membership.role,
        )
        for membership, org in rows
    ]


async def _load_memberships(
    session: AsyncSession, user_id: uuid.UUID
) -> list[tuple[Membership, Organization]]:
    await set_user_context(session, user_id)
    result = await session.execute(
        select(Membership, Organization)
        .join(Organization, Organization.id == Membership.org_id)
        .where(Membership.user_id == user_id, Organization.deleted_at.is_(None))
    )
    rows = [(row[0], row[1]) for row in result.all()]
    rows.sort(key=lambda pair: pair[1].created_at)
    return rows


async def issue_session(*, user_id: uuid.UUID, org_id: uuid.UUID, role: str) -> SessionEnvelope:
    settings = get_settings()
    session_id = str(uuid.uuid4())
    access_token, expires_in = create_access_token(
        user_id=user_id, org_id=org_id, role=role, session_id=session_id
    )
    refresh_token, refresh_ttl = create_refresh_token(
        user_id=user_id, org_id=org_id, role=role, session_id=session_id
    )
    await save_session(
        session_id=session_id,
        record=session_record(user_id=user_id, org_id=org_id, role=role, session_id=session_id),
        user_id=user_id,
        ttl=refresh_ttl,
    )
    logger.info("auth_session_issued", user_id=str(user_id), org_id=str(org_id))
    return SessionEnvelope(
        access_token=access_token,
        refresh_token=refresh_token,
        csrf_token=secrets.token_urlsafe(32),
        expires_in=expires_in or settings.access_token_ttl,
    )


async def register(session: AsyncSession, payload: RegisterRequest) -> tuple[User, Organization]:
    settings = get_settings()
    email = _normalise_email(str(payload.email))

    existing = await session.scalar(select(User).where(User.email == email))
    if existing is not None:
        raise AppError(
            status_code=409,
            title="Email already registered",
            detail="Sign in instead or reset your password",
            code="email_taken",
        )

    problems = password_problems(payload.password, settings)
    if problems:
        raise AppError(
            status_code=422,
            title="Weak password",
            detail="; ".join(problems),
            code="weak_password",
        )

    org_id = uuid7()
    user = User(
        email=email,
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        status=UserStatus.ACTIVE.value,
    )

    try:
        async with tenant_transaction(session, org_id):
            organization = Organization(
                id=org_id, name=payload.org_name.strip(), slug=_slug(payload.org_name)
            )
            session.add(organization)
            session.add(user)
            await session.flush()
            session.add(Membership(org_id=org_id, user_id=user.id, role=OrgRole.OWNER.value))
            session.add(Workspace(org_id=org_id, name="General"))
            session.add(
                Subscription(
                    org_id=org_id,
                    plan=PlanTier.FREE.value,
                    status=SubscriptionStatus.ACTIVE.value,
                    limits=dict(PLAN_LIMITS["free"]),
                )
            )
            await record_audit(
                session,
                org_id=org_id,
                actor_id=user.id,
                action="auth.register",
                target_type="organization",
                target_id=str(org_id),
            )
    except IntegrityError as exc:
        raise AppError(
            status_code=409,
            title="Registration conflict",
            detail="Email or organization already exists",
            code="registration_conflict",
        ) from exc

    token = create_purpose_token(
        user_id=user.id, purpose="verify_email", ttl=settings.email_verify_ttl
    )
    await send_email(
        to=user.email,
        subject="Verify your IntelliDocs email",
        body=(
            "Welcome to IntelliDocs.\n\n"
            f"Verify your email: {settings.app_base_url}/verify-email?token={token}"
        ),
    )
    logger.info("auth_registered", user_id=str(user.id), org_id=str(org_id))
    return user, organization


async def login(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    org_id: uuid.UUID | None,
    ip: str | None,
) -> tuple[User, Organization, SessionEnvelope]:
    normalised = _normalise_email(email)
    user = await session.scalar(
        select(User).where(User.email == normalised, User.deleted_at.is_(None))
    )
    if user is None or not user.password_hash:
        raise AuthError("Invalid credentials", "Email or password is incorrect")
    if not verify_password(user.password_hash, password):
        raise AuthError("Invalid credentials", "Email or password is incorrect")
    if user.status == UserStatus.SUSPENDED.value:
        raise AppError(
            status_code=403,
            title="Account suspended",
            detail="Contact your administrator",
            code="account_suspended",
        )

    async with user_transaction(session, user_id=user.id):
        rows = await _load_memberships(session, user.id)
        if not rows:
            raise AppError(
                status_code=403,
                title="No organization",
                detail="This account has no active organization",
                code="no_organization",
            )
        selected = next(
            ((m, o) for m, o in rows if org_id is None or o.id == org_id),
            None,
        )
        if selected is None:
            raise AppError(
                status_code=403,
                title="No access",
                detail="You are not a member of that organization",
                code="org_forbidden",
            )
        membership, organization = selected
        # Tenant writes (audit_logs) need the tenant bound mid-transaction.
        await set_tenant(session, organization.id)
        user.last_login_at = datetime.now(UTC)
        await record_audit(
            session,
            org_id=organization.id,
            actor_id=user.id,
            action="auth.login",
            target_type="user",
            target_id=str(user.id),
            ip=ip,
        )

    envelope = await issue_session(user_id=user.id, org_id=organization.id, role=membership.role)
    return user, organization, envelope


async def rotate_session(
    session: AsyncSession, refresh_token: str
) -> tuple[User, Organization, SessionEnvelope]:
    claims = decode_token(refresh_token, expected_type="refresh")
    session_id = str(claims.get("sid", ""))
    record = await load_session(session_id)
    if record is None or record.get("user_id") != claims.get("sub"):
        raise AuthError("Session expired", "Sign in again")

    user_id = uuid.UUID(str(claims["sub"]))
    org_id = uuid.UUID(str(claims["org"]))
    user = await session.get(User, user_id)
    if user is None or user.status == UserStatus.SUSPENDED.value:
        await revoke_session(session_id=session_id, user_id=user_id)
        raise AuthError("Session expired", "Sign in again")

    async with user_transaction(session, user_id=user_id):
        membership = await session.scalar(
            select(Membership).where(Membership.user_id == user_id, Membership.org_id == org_id)
        )
        organization = await session.get(Organization, org_id)
    if membership is None or organization is None:
        await revoke_session(session_id=session_id, user_id=user_id)
        raise AuthError("Session expired", "Sign in again")

    await revoke_session(session_id=session_id, user_id=user_id)
    envelope = await issue_session(user_id=user_id, org_id=org_id, role=membership.role)
    return user, organization, envelope


async def logout(session: AsyncSession, principal_user_id: uuid.UUID, session_id: str) -> None:
    if await session_is_active(session_id):
        await revoke_session(session_id=session_id, user_id=principal_user_id)
    logger.info("auth_logout", user_id=str(principal_user_id))


async def load_me(
    session: AsyncSession, user_id: uuid.UUID, active_org_id: uuid.UUID
) -> MeResponse:
    user = await session.get(User, user_id)
    if user is None:
        raise AuthError("Account missing", "The account no longer exists")
    async with user_transaction(session, user_id=user_id):
        rows = await _load_memberships(session, user_id)
    return MeResponse(
        user=user_summary(user),
        memberships=_membership_summaries(rows),
        active_org_id=active_org_id,
    )


async def load_session_context(
    session: AsyncSession, user_id: uuid.UUID, org_id: uuid.UUID
) -> tuple[User, Organization, list[tuple[Membership, Organization]]]:
    user = await session.get(User, user_id)
    if user is None:
        raise AuthError("Account missing", "The account no longer exists")
    async with user_transaction(session, user_id=user_id):
        rows = await _load_memberships(session, user_id)
    organization = next((org for _, org in rows if org.id == org_id), None)
    if organization is None:
        raise AuthError("Session expired", "Organization membership revoked")
    return user, organization, rows


async def switch_org(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    current_session_id: str,
    new_org_id: uuid.UUID,
) -> tuple[Organization, SessionEnvelope]:
    user = await session.get(User, user_id)
    if user is None:
        raise AuthError("Account missing", "The account no longer exists")
    async with user_transaction(session, user_id=user_id):
        membership = await session.scalar(
            select(Membership).where(Membership.user_id == user_id, Membership.org_id == new_org_id)
        )
        organization = await session.get(Organization, new_org_id)
    if membership is None or organization is None:
        raise AppError(
            status_code=403,
            title="Forbidden",
            detail="You are not a member of that organization",
            code="org_forbidden",
        )
    await revoke_session(session_id=current_session_id, user_id=user_id)
    envelope = await issue_session(user_id=user_id, org_id=new_org_id, role=membership.role)
    return organization, envelope


async def request_password_reset(session: AsyncSession, email: str) -> None:
    settings = get_settings()
    user = await session.scalar(
        select(User).where(User.email == _normalise_email(email), User.deleted_at.is_(None))
    )
    if user is None:
        # Do not leak account existence.
        logger.info("auth_reset_requested_unknown", email=_normalise_email(email))
        return
    token = create_purpose_token(
        user_id=user.id, purpose="password_reset", ttl=settings.password_reset_ttl
    )
    await send_email(
        to=user.email,
        subject="Reset your IntelliDocs password",
        body=(
            "A password reset was requested.\n\n"
            f"Reset it: {settings.app_base_url}/reset-password?token={token}\n"
            "If you did not request this, ignore the email."
        ),
    )


async def confirm_password_reset(session: AsyncSession, token: str, new_password: str) -> None:
    settings = get_settings()
    claims = decode_purpose_token(token, "password_reset")
    if not await consume_purpose_token(
        purpose="password_reset", token_id=str(claims["jti"]), ttl=settings.password_reset_ttl
    ):
        raise AppError(
            status_code=400,
            title="Invalid reset link",
            detail="This link has already been used",
            code="token_used",
        )
    problems = password_problems(new_password, settings)
    if problems:
        raise AppError(
            status_code=422,
            title="Weak password",
            detail="; ".join(problems),
            code="weak_password",
        )
    user = await session.get(User, uuid.UUID(str(claims["sub"])))
    if user is None or user.deleted_at is not None:
        raise AuthError("Account missing", "The account no longer exists")
    user.password_hash = hash_password(new_password)
    await session.commit()
    await revoke_all_sessions(user.id)
    await send_email(
        to=user.email,
        subject="Your IntelliDocs password changed",
        body="Your password was changed and all sessions were signed out.",
    )
    logger.info("auth_password_reset", user_id=str(user.id))


async def verify_email(session: AsyncSession, token: str) -> None:
    settings = get_settings()
    claims = decode_purpose_token(token, "verify_email")
    if not await consume_purpose_token(
        purpose="verify_email", token_id=str(claims["jti"]), ttl=settings.email_verify_ttl
    ):
        raise AppError(
            status_code=400,
            title="Invalid verification link",
            detail="This link has already been used",
            code="token_used",
        )
    user = await session.get(User, uuid.UUID(str(claims["sub"])))
    if user is None:
        raise AuthError("Account missing", "The account no longer exists")
    user.email_verified_at = datetime.now(UTC)
    if user.status == UserStatus.PENDING.value:
        user.status = UserStatus.ACTIVE.value
    await session.commit()
    logger.info("auth_email_verified", user_id=str(user.id))


async def provision_google_user(
    session: AsyncSession, *, email: str, name: str, subject: str
) -> tuple[User, Organization]:
    normalised = _normalise_email(email)
    existing = await session.scalar(select(User).where(User.email == normalised))
    if existing is not None:
        if existing.email_verified_at is None:
            existing.email_verified_at = datetime.now(UTC)
            existing.status = UserStatus.ACTIVE.value
            await session.commit()
        # Resolve the user's primary organization.
        async with user_transaction(session, user_id=existing.id):
            rows = await _load_memberships(session, existing.id)
        if not rows:
            organization = await _create_personal_org(session, existing, name)
            return existing, organization
        return existing, rows[0][1]

    user = User(
        email=normalised,
        name=name or normalised.split("@")[0],
        status=UserStatus.ACTIVE.value,
        email_verified_at=datetime.now(UTC),
    )
    session.add(user)
    await session.flush()
    organization = await _create_personal_org(session, user, name)
    logger.info("auth_google_provisioned", user_id=str(user.id), sub=subject[:8])
    return user, organization


async def _create_personal_org(
    session: AsyncSession, user: User, display_name: str
) -> Organization:
    org_id = uuid7()
    org_name = f"{display_name or user.name}'s workspace"[:200]
    async with tenant_transaction(session, org_id):
        organization = Organization(id=org_id, name=org_name, slug=_slug(org_name))
        session.add(organization)
        session.add(Membership(org_id=org_id, user_id=user.id, role=OrgRole.OWNER.value))
        session.add(Workspace(org_id=org_id, name="General"))
        session.add(
            Subscription(
                org_id=org_id,
                plan=PlanTier.FREE.value,
                status=SubscriptionStatus.ACTIVE.value,
                limits=dict(PLAN_LIMITS["free"]),
            )
        )
    return organization


async def auth_session_response(
    session: AsyncSession,
    *,
    user: User,
    organization: Organization,
    envelope: SessionEnvelope,
) -> AuthSessionResponse:
    async with user_transaction(session, user_id=user.id):
        rows = await _load_memberships(session, user.id)
    return AuthSessionResponse(
        user=user_summary(user),
        organization=org_summary(organization),
        memberships=_membership_summaries(rows),
        access_token=envelope.access_token,
        expires_in=envelope.expires_in,
        csrf_token=envelope.csrf_token,
    )


__all__ = [
    "SessionEnvelope",
    "auth_session_response",
    "confirm_password_reset",
    "load_me",
    "load_session_context",
    "login",
    "logout",
    "provision_google_user",
    "register",
    "request_password_reset",
    "rotate_session",
    "switch_org",
    "verify_email",
]

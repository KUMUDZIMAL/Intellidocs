"""Organization, member, invitation and workspace services."""

from __future__ import annotations

import hashlib
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import cast

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.audit import record_audit
from app.auth.deps import Principal
from app.auth.email import send_email
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.enums import JobStatus, OrgRole
from app.db.models.conversation import Conversation
from app.db.models.document import Document
from app.db.models.intelligence import Comparison, Extraction
from app.db.models.invitation import Invitation
from app.db.models.membership import Membership
from app.db.models.organization import Organization
from app.db.models.report import Report
from app.db.models.user import User
from app.db.models.workspace import Workspace
from app.db.tenant import set_invite_token, set_tenant, tenant_transaction
from app.schemas.organizations import (
    InvitationCreate,
    InvitationRead,
    MemberRead,
    MemberUpdate,
    OrganizationRead,
    OrganizationUpdate,
    WorkspaceCreate,
    WorkspaceRead,
    WorkspaceUpdate,
)

logger = structlog.get_logger(__name__)

INVITATION_TTL_DAYS = 7
_SLUG_STRIP = re.compile(r"[^a-z0-9]+")


def _not_found(what: str) -> AppError:
    return AppError(status_code=404, title=f"{what} not found", code="not_found")


def _forbidden(detail: str) -> AppError:
    return AppError(status_code=403, title="Forbidden", detail=detail, code="permission_denied")


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _assert_same_org(principal: Principal, org_id: uuid.UUID) -> None:
    if principal.org_id != org_id:
        raise _not_found("Organization")


async def _membership(
    session: AsyncSession, org_id: uuid.UUID, user_id: uuid.UUID
) -> Membership | None:
    return cast(
        Membership | None,
        await session.scalar(
            select(Membership).where(Membership.org_id == org_id, Membership.user_id == user_id)
        ),
    )


async def get_organization(
    session: AsyncSession, principal: Principal, org_id: uuid.UUID
) -> OrganizationRead:
    _assert_same_org(principal, org_id)
    async with tenant_transaction(session, principal.org_id):
        organization = await session.get(Organization, org_id)
        if organization is None or organization.deleted_at is not None:
            raise _not_found("Organization")
        return OrganizationRead.model_validate(organization)


async def update_organization(
    session: AsyncSession, principal: Principal, org_id: uuid.UUID, payload: OrganizationUpdate
) -> OrganizationRead:
    _assert_same_org(principal, org_id)
    async with tenant_transaction(session, principal.org_id):
        organization = await session.get(Organization, org_id)
        if organization is None or organization.deleted_at is not None:
            raise _not_found("Organization")
        organization.name = payload.name.strip()
        await record_audit(
            session,
            org_id=org_id,
            actor_id=principal.user_id,
            action="organization.updated",
            target_type="organization",
            target_id=str(org_id),
        )
        return OrganizationRead.model_validate(organization)


async def _workspace_counts(
    session: AsyncSession, org_id: uuid.UUID
) -> dict[str, dict[uuid.UUID, tuple[int, int]]]:
    async with tenant_transaction(session, org_id):
        document_rows = (
            await session.execute(
                select(
                    Document.workspace_id,
                    func.count(Document.id),
                    func.count(Document.id).filter(Document.status == "ready"),
                )
                .where(Document.org_id == org_id, Document.deleted_at.is_(None))
                .group_by(Document.workspace_id)
            )
        ).all()
        conversation_rows = (
            await session.execute(
                select(Conversation.workspace_id, func.count(Conversation.id))
                .where(Conversation.org_id == org_id, Conversation.deleted_at.is_(None))
                .group_by(Conversation.workspace_id)
            )
        ).all()
        comparison_rows = (
            await session.execute(
                select(Comparison.workspace_id, func.count(Comparison.id))
                .where(
                    Comparison.org_id == org_id,
                    Comparison.workspace_id.is_not(None),
                    Comparison.status == JobStatus.SUCCEEDED.value,
                )
                .group_by(Comparison.workspace_id)
            )
        ).all()
        extraction_rows = (
            await session.execute(
                select(Extraction.workspace_id, func.count(Extraction.id))
                .where(
                    Extraction.org_id == org_id,
                    Extraction.workspace_id.is_not(None),
                    Extraction.status == JobStatus.SUCCEEDED.value,
                )
                .group_by(Extraction.workspace_id)
            )
        ).all()
        report_rows = (
            await session.execute(
                select(Report.workspace_id, func.count(Report.id))
                .where(Report.org_id == org_id, Report.workspace_id.is_not(None))
                .group_by(Report.workspace_id)
            )
        ).all()
    documents = {row[0]: (int(row[1] or 0), int(row[2] or 0)) for row in document_rows}
    conversations = {row[0]: int(row[1] or 0) for row in conversation_rows}
    comparisons = {row[0]: int(row[1] or 0) for row in comparison_rows}
    extractions = {row[0]: int(row[1] or 0) for row in extraction_rows}
    reports = {row[0]: int(row[1] or 0) for row in report_rows}
    return {
        "documents": documents,
        "conversations": {key: (value, 0) for key, value in conversations.items()},
        "comparisons": {key: (value, 0) for key, value in comparisons.items()},
        "extractions": {key: (value, 0) for key, value in extractions.items()},
        "reports": {key: (value, 0) for key, value in reports.items()},
    }


async def list_workspaces(
    session: AsyncSession, principal: Principal, org_id: uuid.UUID
) -> list[WorkspaceRead]:
    _assert_same_org(principal, org_id)
    async with tenant_transaction(session, principal.org_id):
        rows = (
            await session.scalars(
                select(Workspace)
                .where(Workspace.org_id == org_id, Workspace.deleted_at.is_(None))
                .order_by(Workspace.created_at)
            )
        ).all()
    counts = await _workspace_counts(session, org_id)
    items: list[WorkspaceRead] = []
    for workspace in rows:
        documents = counts["documents"].get(workspace.id, (0, 0))
        items.append(
            WorkspaceRead(
                id=workspace.id,
                name=workspace.name,
                description=workspace.description,
                created_at=workspace.created_at,
                updated_at=workspace.updated_at,
                document_count=documents[0],
                ready_count=documents[1],
                conversation_count=counts["conversations"].get(workspace.id, (0, 0))[0],
                comparison_count=counts["comparisons"].get(workspace.id, (0, 0))[0],
                extraction_count=counts["extractions"].get(workspace.id, (0, 0))[0],
                report_count=counts["reports"].get(workspace.id, (0, 0))[0],
            )
        )
    return items


async def create_workspace(
    session: AsyncSession, principal: Principal, org_id: uuid.UUID, payload: WorkspaceCreate
) -> WorkspaceRead:
    _assert_same_org(principal, org_id)
    async with tenant_transaction(session, principal.org_id):
        existing = await session.scalar(
            select(Workspace).where(
                Workspace.org_id == org_id, Workspace.name == payload.name.strip()
            )
        )
        if existing is not None:
            raise AppError(
                status_code=409,
                title="Project exists",
                detail="A project with that name already exists",
                code="workspace_exists",
            )
        description = payload.description.strip() if payload.description else None
        workspace = Workspace(
            org_id=org_id,
            name=payload.name.strip(),
            description=description or None,
        )
        session.add(workspace)
        await session.flush()
        await record_audit(
            session,
            org_id=org_id,
            actor_id=principal.user_id,
            action="workspace.created",
            target_type="workspace",
            target_id=str(workspace.id),
        )
        return WorkspaceRead.model_validate(workspace)


async def update_workspace(
    session: AsyncSession,
    principal: Principal,
    org_id: uuid.UUID,
    workspace_id: uuid.UUID,
    payload: WorkspaceUpdate,
) -> WorkspaceRead:
    _assert_same_org(principal, org_id)
    async with tenant_transaction(session, principal.org_id):
        workspace = await session.get(Workspace, workspace_id)
        if workspace is None or workspace.deleted_at is not None:
            raise _not_found("Project")
        if payload.name is not None:
            new_name = payload.name.strip()
            if new_name != workspace.name:
                duplicate = await session.scalar(
                    select(Workspace).where(
                        Workspace.org_id == org_id,
                        Workspace.name == new_name,
                        Workspace.id != workspace_id,
                    )
                )
                if duplicate is not None:
                    raise AppError(
                        status_code=409,
                        title="Project exists",
                        detail="A project with that name already exists",
                        code="workspace_exists",
                    )
            workspace.name = new_name
        if "description" in payload.model_fields_set:
            workspace.description = (
                payload.description.strip() if payload.description else None
            ) or None
        await record_audit(
            session,
            org_id=org_id,
            actor_id=principal.user_id,
            action="workspace.updated",
            target_type="workspace",
            target_id=str(workspace.id),
        )
        return WorkspaceRead.model_validate(workspace)


async def list_members(
    session: AsyncSession, principal: Principal, org_id: uuid.UUID
) -> list[MemberRead]:
    _assert_same_org(principal, org_id)
    async with tenant_transaction(session, principal.org_id):
        rows = (
            await session.execute(
                select(Membership, User)
                .join(User, User.id == Membership.user_id)
                .where(Membership.org_id == org_id)
                .order_by(Membership.created_at)
            )
        ).all()
        return [
            MemberRead(
                user_id=user.id,
                email=user.email,
                name=user.name,
                role=membership.role,
                status=user.status,
                joined_at=membership.created_at,
            )
            for membership, user in rows
        ]


async def invite_member(
    session: AsyncSession, principal: Principal, org_id: uuid.UUID, payload: InvitationCreate
) -> InvitationRead:
    _assert_same_org(principal, org_id)
    if payload.role == OrgRole.OWNER:
        raise AppError(
            status_code=422,
            title="Invalid role",
            detail="Ownership can only be transferred by the current owner",
            code="invalid_role",
        )
    settings = get_settings()
    email = str(payload.email).strip().lower()

    async with tenant_transaction(session, principal.org_id):
        existing_user = await session.scalar(select(User).where(User.email == email))
        if existing_user is not None:
            membership = await _membership(session, org_id, existing_user.id)
            if membership is not None:
                raise AppError(
                    status_code=409,
                    title="Already a member",
                    detail="That user already belongs to this organization",
                    code="already_member",
                )

        now = datetime.now(UTC)
        pending = await session.scalar(
            select(Invitation).where(
                Invitation.org_id == org_id,
                func.lower(Invitation.email) == email,
                Invitation.accepted_at.is_(None),
                Invitation.expires_at > now,
            )
        )
        if pending is not None:
            raise AppError(
                status_code=409,
                title="Invitation pending",
                detail="An invitation for that email is already outstanding",
                code="invitation_pending",
            )

        token = secrets.token_urlsafe(32)
        invitation = Invitation(
            org_id=org_id,
            email=email,
            token_hash=_hash_token(token),
            role=payload.role.value,
            expires_at=now + timedelta(days=INVITATION_TTL_DAYS),
            invited_by=principal.user_id,
        )
        session.add(invitation)
        await session.flush()
        await record_audit(
            session,
            org_id=org_id,
            actor_id=principal.user_id,
            action="member.invited",
            target_type="invitation",
            target_id=str(invitation.id),
            meta={"role": payload.role.value},
        )
        read = InvitationRead(
            id=invitation.id,
            email=invitation.email,
            role=invitation.role,
            expires_at=invitation.expires_at,
            accepted_at=invitation.accepted_at,
            created_at=invitation.created_at,
        )

    await send_email(
        to=email,
        subject="You are invited to IntelliDocs",
        body=(
            f"Join the organization at: "
            f"{settings.app_base_url}/invitations/accept?token={token}\n"
            f"The invitation expires in {INVITATION_TTL_DAYS} days."
        ),
    )
    logger.info("member_invited", org_id=str(org_id), invitation_id=str(read.id))
    return read


async def list_invitations(
    session: AsyncSession, principal: Principal, org_id: uuid.UUID
) -> list[InvitationRead]:
    _assert_same_org(principal, org_id)
    async with tenant_transaction(session, principal.org_id):
        rows = (
            await session.scalars(
                select(Invitation)
                .where(Invitation.org_id == org_id, Invitation.accepted_at.is_(None))
                .order_by(Invitation.created_at.desc())
            )
        ).all()
        return [
            InvitationRead(
                id=invitation.id,
                email=invitation.email,
                role=invitation.role,
                expires_at=invitation.expires_at,
                accepted_at=invitation.accepted_at,
                created_at=invitation.created_at,
            )
            for invitation in rows
        ]


async def revoke_invitation(
    session: AsyncSession, principal: Principal, org_id: uuid.UUID, invitation_id: uuid.UUID
) -> None:
    _assert_same_org(principal, org_id)
    async with tenant_transaction(session, principal.org_id):
        invitation = await session.get(Invitation, invitation_id)
        if invitation is None or invitation.org_id != org_id:
            raise _not_found("Invitation")
        await session.delete(invitation)
        await record_audit(
            session,
            org_id=org_id,
            actor_id=principal.user_id,
            action="invitation.revoked",
            target_type="invitation",
            target_id=str(invitation_id),
        )


async def accept_invitation(session: AsyncSession, user: User, token: str) -> OrganizationRead:
    token_hash = _hash_token(token)
    await set_invite_token(session, token_hash)
    invitation = await session.scalar(select(Invitation).where(Invitation.token_hash == token_hash))
    if invitation is None:
        raise AppError(
            status_code=404,
            title="Invitation not found",
            detail="The link is invalid or has been revoked",
            code="invitation_not_found",
        )
    if invitation.accepted_at is not None:
        raise AppError(
            status_code=409,
            title="Invitation already used",
            code="invitation_used",
        )
    if invitation.expires_at <= datetime.now(UTC):
        raise AppError(
            status_code=410,
            title="Invitation expired",
            detail="Ask an administrator for a new invitation",
            code="invitation_expired",
        )
    if invitation.email.lower() != user.email.lower():
        raise _forbidden("This invitation was issued to a different email address")

    org_id = invitation.org_id
    await set_tenant(session, org_id)
    existing = await _membership(session, org_id, user.id)
    if existing is None:
        session.add(Membership(org_id=org_id, user_id=user.id, role=invitation.role))
    invitation.accepted_at = datetime.now(UTC)
    await record_audit(
        session,
        org_id=org_id,
        actor_id=user.id,
        action="invitation.accepted",
        target_type="invitation",
        target_id=str(invitation.id),
    )
    organization = await session.get(Organization, org_id)
    if organization is None:
        raise _not_found("Organization")
    read = OrganizationRead.model_validate(organization)
    await session.commit()
    logger.info("invitation_accepted", org_id=str(org_id), user_id=str(user.id))
    return read


async def update_member_role(
    session: AsyncSession,
    principal: Principal,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: MemberUpdate,
) -> MemberRead:
    _assert_same_org(principal, org_id)
    if payload.role == OrgRole.OWNER:
        raise AppError(
            status_code=422,
            title="Invalid role",
            detail="Ownership cannot be granted through this endpoint",
            code="invalid_role",
        )
    async with tenant_transaction(session, principal.org_id):
        target = await _membership(session, org_id, user_id)
        if target is None:
            raise _not_found("Member")
        if target.role == OrgRole.OWNER.value:
            raise _forbidden("The owner's role cannot be changed")
        target.role = payload.role.value
        user = await session.get(User, user_id)
        if user is None:
            raise _not_found("User")
        await record_audit(
            session,
            org_id=org_id,
            actor_id=principal.user_id,
            action="member.role_changed",
            target_type="membership",
            target_id=str(target.id),
            meta={"role": payload.role.value},
        )
        return MemberRead(
            user_id=user.id,
            email=user.email,
            name=user.name,
            role=target.role,
            status=user.status,
            joined_at=target.created_at,
        )


async def remove_member(
    session: AsyncSession, principal: Principal, org_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    _assert_same_org(principal, org_id)
    async with tenant_transaction(session, principal.org_id):
        target = await _membership(session, org_id, user_id)
        if target is None:
            raise _not_found("Member")
        if target.role == OrgRole.OWNER.value:
            raise _forbidden("The owner cannot be removed")
        if target.user_id == principal.user_id and principal.role != OrgRole.OWNER.value:
            raise _forbidden("Leave the organization from the owner account instead")
        await session.delete(target)
        await record_audit(
            session,
            org_id=org_id,
            actor_id=principal.user_id,
            action="member.removed",
            target_type="membership",
            target_id=str(target.id),
        )

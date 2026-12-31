"""Organization, member, invitation, workspace and quota routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import PrincipalDep, csrf_protect, require_roles
from app.core.deps import get_session
from app.core.errors import AppError
from app.db.enums import OrgRole
from app.db.models.user import User
from app.schemas.documents import StorageUsage
from app.schemas.organizations import (
    InvitationAccept,
    InvitationCreate,
    InvitationRead,
    MemberRead,
    MemberUpdate,
    MessageResponse,
    OrganizationRead,
    OrganizationUpdate,
    WorkspaceCreate,
    WorkspaceRead,
    WorkspaceUpdate,
)
from app.services import documents as documents_service
from app.services import organizations as org_service

router = APIRouter(tags=["organizations"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]

ADMIN_ROLES = (OrgRole.OWNER, OrgRole.ADMIN)


@router.get("/organizations/{org_id}", response_model=OrganizationRead)
async def get_organization(
    org_id: uuid.UUID, principal: PrincipalDep, session: SessionDep
) -> OrganizationRead:
    return await org_service.get_organization(session, principal, org_id)


@router.patch(
    "/organizations/{org_id}",
    response_model=OrganizationRead,
    dependencies=[Depends(csrf_protect)],
)
async def update_organization(
    org_id: uuid.UUID,
    body: OrganizationUpdate,
    principal: PrincipalDep,
    session: SessionDep,
) -> OrganizationRead:
    require_roles(principal, *ADMIN_ROLES)
    return await org_service.update_organization(session, principal, org_id, body)


@router.get("/organizations/{org_id}/storage", response_model=StorageUsage)
async def get_storage_usage(
    org_id: uuid.UUID, principal: PrincipalDep, session: SessionDep
) -> StorageUsage:
    if org_id != principal.org_id:
        raise AppError(status_code=404, title="Organization not found", code="not_found")
    return await documents_service.storage_usage(session, principal)


@router.get("/organizations/{org_id}/workspaces", response_model=list[WorkspaceRead])
async def list_workspaces(
    org_id: uuid.UUID, principal: PrincipalDep, session: SessionDep
) -> list[WorkspaceRead]:
    return await org_service.list_workspaces(session, principal, org_id)


@router.post(
    "/organizations/{org_id}/workspaces",
    response_model=WorkspaceRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(csrf_protect)],
)
async def create_workspace(
    org_id: uuid.UUID,
    body: WorkspaceCreate,
    principal: PrincipalDep,
    session: SessionDep,
) -> WorkspaceRead:
    require_roles(principal, *ADMIN_ROLES)
    return await org_service.create_workspace(session, principal, org_id, body)


@router.patch(
    "/organizations/{org_id}/workspaces/{workspace_id}",
    response_model=WorkspaceRead,
    dependencies=[Depends(csrf_protect)],
    summary="Update a project (workspace) name or description",
)
async def update_workspace(
    org_id: uuid.UUID,
    workspace_id: uuid.UUID,
    body: WorkspaceUpdate,
    principal: PrincipalDep,
    session: SessionDep,
) -> WorkspaceRead:
    require_roles(principal, *ADMIN_ROLES)
    return await org_service.update_workspace(session, principal, org_id, workspace_id, body)


@router.get("/organizations/{org_id}/members", response_model=list[MemberRead])
async def list_members(
    org_id: uuid.UUID, principal: PrincipalDep, session: SessionDep
) -> list[MemberRead]:
    return await org_service.list_members(session, principal, org_id)


@router.patch(
    "/organizations/{org_id}/members/{user_id}",
    response_model=MemberRead,
    dependencies=[Depends(csrf_protect)],
)
async def update_member_role(
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    body: MemberUpdate,
    principal: PrincipalDep,
    session: SessionDep,
) -> MemberRead:
    require_roles(principal, OrgRole.OWNER)
    return await org_service.update_member_role(session, principal, org_id, user_id, body)


@router.delete(
    "/organizations/{org_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[Depends(csrf_protect)],
)
async def remove_member(
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> Response:
    require_roles(principal, *ADMIN_ROLES)
    await org_service.remove_member(session, principal, org_id, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/organizations/{org_id}/invitations", response_model=list[InvitationRead])
async def list_invitations(
    org_id: uuid.UUID, principal: PrincipalDep, session: SessionDep
) -> list[InvitationRead]:
    require_roles(principal, *ADMIN_ROLES)
    return await org_service.list_invitations(session, principal, org_id)


@router.post(
    "/organizations/{org_id}/invitations",
    response_model=InvitationRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(csrf_protect)],
)
async def invite_member(
    org_id: uuid.UUID,
    body: InvitationCreate,
    principal: PrincipalDep,
    session: SessionDep,
) -> InvitationRead:
    require_roles(principal, *ADMIN_ROLES)
    return await org_service.invite_member(session, principal, org_id, body)


@router.delete(
    "/organizations/{org_id}/invitations/{invitation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[Depends(csrf_protect)],
)
async def revoke_invitation(
    org_id: uuid.UUID,
    invitation_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> Response:
    require_roles(principal, *ADMIN_ROLES)
    await org_service.revoke_invitation(session, principal, org_id, invitation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/invitations/accept",
    response_model=MessageResponse,
    dependencies=[Depends(csrf_protect)],
    summary="Accept an invitation for the signed-in account",
)
async def accept_invitation(
    body: InvitationAccept,
    principal: PrincipalDep,
    session: SessionDep,
) -> MessageResponse:
    user = await session.get(User, principal.user_id)
    if user is None:
        raise AppError(status_code=401, title="Account missing", code="account_missing")
    organization = await org_service.accept_invitation(session, user, body.token)
    return MessageResponse(ok=True, message=f"Joined {organization.name}")

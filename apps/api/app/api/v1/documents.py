"""Document upload intent, commit, library, download and deletion routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import PrincipalDep, csrf_protect, require_roles
from app.core.config import get_settings
from app.core.deps import get_session
from app.core.rate_limit import enforce_rate_limit
from app.db.enums import DocumentStatus, OrgRole
from app.schemas.documents import (
    CommitUploadRequest,
    DocumentList,
    DocumentPages,
    DocumentSummary,
    DocumentUpdate,
    DownloadUrlResponse,
    UploadIntentRequest,
    UploadIntentResponse,
)
from app.services import documents as document_service

router = APIRouter(tags=["documents"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]

ADMIN_ROLES = (OrgRole.OWNER, OrgRole.ADMIN)


@router.post(
    "/workspaces/{workspace_id}/documents/upload-intent",
    response_model=UploadIntentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(csrf_protect)],
    summary="Create a document and presigned PUT URL",
)
async def create_upload_intent(
    workspace_id: uuid.UUID,
    body: UploadIntentRequest,
    principal: PrincipalDep,
    session: SessionDep,
) -> UploadIntentResponse:
    await enforce_rate_limit(
        bucket="upload",
        identifier=f"{principal.org_id}:{principal.user_id}",
        limit=get_settings().upload_rate_limit_per_min,
        window_seconds=60,
    )
    return await document_service.create_upload_intent(session, principal, workspace_id, body)


@router.post(
    "/documents/{document_id}/commit",
    response_model=DocumentSummary,
    dependencies=[Depends(csrf_protect)],
    summary="Verify the uploaded object and queue it",
)
async def commit_upload(
    document_id: uuid.UUID,
    body: CommitUploadRequest,
    principal: PrincipalDep,
    session: SessionDep,
) -> DocumentSummary:
    return await document_service.commit_upload(session, principal, document_id, body.sha256)


@router.get(
    "/workspaces/{workspace_id}/documents",
    response_model=DocumentList,
    summary="List documents in a workspace",
)
async def list_documents(
    workspace_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
    document_status: DocumentStatus | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> DocumentList:
    return await document_service.list_documents(
        session,
        principal,
        workspace_id,
        status=document_status,
        query=q,
        limit=limit,
        offset=offset,
    )


@router.get("/documents/{document_id}", response_model=DocumentSummary)
async def get_document(
    document_id: uuid.UUID, principal: PrincipalDep, session: SessionDep
) -> DocumentSummary:
    return await document_service.get_document(session, principal, document_id)


@router.patch(
    "/documents/{document_id}",
    response_model=DocumentSummary,
    dependencies=[Depends(csrf_protect)],
)
async def update_document(
    document_id: uuid.UUID,
    body: DocumentUpdate,
    principal: PrincipalDep,
    session: SessionDep,
) -> DocumentSummary:
    return await document_service.update_document(session, principal, document_id, body)


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[Depends(csrf_protect)],
)
async def delete_document(
    document_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
    hard: bool = Query(default=False, description="Permanently purge vectors, objects and rows"),
) -> Response:
    require_roles(principal, *ADMIN_ROLES)
    if hard:
        await document_service.request_hard_delete(session, principal, document_id)
    else:
        await document_service.soft_delete_document(session, principal, document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/documents/{document_id}/download-url",
    response_model=DownloadUrlResponse,
    summary="Short-lived presigned download URL",
)
async def get_download_url(
    document_id: uuid.UUID, principal: PrincipalDep, session: SessionDep
) -> DownloadUrlResponse:
    return await document_service.download_url(session, principal, document_id)


@router.get(
    "/documents/{document_id}/pages",
    response_model=DocumentPages,
    summary="Extracted page text for the current version",
)
async def list_pages(
    document_id: uuid.UUID, principal: PrincipalDep, session: SessionDep
) -> DocumentPages:
    return await document_service.list_pages(session, principal, document_id)


@router.post(
    "/documents/{document_id}/reprocess",
    response_model=DocumentSummary,
    dependencies=[Depends(csrf_protect)],
    summary="Queue the document for parsing again",
)
async def reprocess_document(
    document_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> DocumentSummary:
    require_roles(principal, *ADMIN_ROLES)
    return await document_service.request_reprocess(session, principal, document_id)

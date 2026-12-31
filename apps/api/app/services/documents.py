"""Document upload intents, commit, library queries and storage quota."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.audit import record_audit
from app.auth.deps import Principal
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.enums import DocumentStatus, UsageKind
from app.db.models.chunk import Chunk
from app.db.models.document import Document, DocumentVersion
from app.db.models.page import Page
from app.db.models.workspace import Workspace
from app.db.session import get_session_factory
from app.db.tenant import tenant_transaction
from app.schemas.documents import (
    DocumentList,
    DocumentPages,
    DocumentSummary,
    DocumentUpdate,
    DownloadUrlResponse,
    PageRead,
    StorageUsage,
    UploadIntentRequest,
    UploadIntentResponse,
)
from app.services import storage
from app.services.queue import enqueue_ingest, enqueue_purge_document
from app.services.usage import check_quota_in_transaction, get_effective_limits
from app.services.vectorstore import VectorStore, get_vector_store, namespace_for_org

logger = structlog.get_logger(__name__)

MB = 1024 * 1024
DOWNLOAD_TTL = 300


def _not_found(what: str) -> AppError:
    return AppError(status_code=404, title=f"{what} not found", code="not_found")


def _stem(filename: str) -> str:
    name = filename.rsplit("/", 1)[-1]
    base = name.rsplit(".", 1)[0].strip()
    return (base or "Untitled document")[:500]


def _summary(document: Document, version: DocumentVersion | None) -> DocumentSummary:
    return DocumentSummary(
        id=document.id,
        workspace_id=document.workspace_id,
        title=document.title,
        status=document.status,
        doc_type=document.doc_type,
        tags=list(document.tags or []),
        page_count=version.page_count if version else 0,
        size_bytes=version.size_bytes if version else 0,
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


async def _load_workspace(session: AsyncSession, workspace_id: uuid.UUID) -> Workspace:
    workspace = await session.get(Workspace, workspace_id)
    if workspace is None or workspace.deleted_at is not None:
        raise _not_found("Workspace")
    return workspace


async def _current_version(session: AsyncSession, document: Document) -> DocumentVersion | None:
    if document.current_version_id is None:
        return None
    return await session.get(DocumentVersion, document.current_version_id)


async def storage_usage(session: AsyncSession, principal: Principal) -> StorageUsage:
    async with tenant_transaction(session, principal.org_id):
        used, limit = await _usage_for(session, principal.org_id)
        count = await session.scalar(
            select(func.count()).select_from(Document).where(Document.deleted_at.is_(None))
        )
    return StorageUsage(used_bytes=used, limit_bytes=limit, document_count=int(count or 0))


async def _usage_for(session: AsyncSession, org_id: uuid.UUID) -> tuple[int, int]:
    used = await session.scalar(
        select(func.coalesce(func.sum(DocumentVersion.size_bytes), 0)).where(
            DocumentVersion.org_id == org_id
        )
    )
    _, limits = await get_effective_limits(session, org_id)
    return int(used or 0), int(limits.get("storage_bytes", 0))


async def create_upload_intent(
    session: AsyncSession,
    principal: Principal,
    workspace_id: uuid.UUID,
    payload: UploadIntentRequest,
) -> UploadIntentResponse:
    settings = get_settings()
    max_bytes = settings.max_upload_mb * MB
    if payload.size_bytes > max_bytes:
        raise AppError(
            status_code=413,
            title="File too large",
            detail=f"Maximum upload size is {settings.max_upload_mb} MB",
            code="file_too_large",
        )
    if not payload.filename.lower().endswith(".pdf"):
        raise AppError(
            status_code=422,
            title="Unsupported file type",
            detail="Only PDF uploads are supported in this phase",
            code="unsupported_type",
        )

    document_id = uuid.uuid4()
    version_id = uuid.uuid4()

    async with tenant_transaction(session, principal.org_id):
        workspace = await _load_workspace(session, workspace_id)
        await check_quota_in_transaction(session, org_id=principal.org_id, metric=UsageKind.PAGES)

        duplicate = await session.scalar(
            select(DocumentVersion.id)
            .join(Document, Document.id == DocumentVersion.document_id)
            .where(
                Document.workspace_id == workspace.id,
                Document.deleted_at.is_(None),
                DocumentVersion.sha256 == payload.sha256,
            )
        )
        if duplicate is not None:
            raise AppError(
                status_code=409,
                title="Duplicate document",
                detail="A document with the same checksum already exists in this workspace",
                code="duplicate_document",
            )

        used, limit = await _usage_for(session, principal.org_id)
        if used + payload.size_bytes > limit:
            raise AppError(
                status_code=413,
                title="Storage quota exceeded",
                detail="Upgrade your plan or delete documents to free space",
                code="storage_quota_exceeded",
            )

        s3_key = storage.build_object_key(
            org_id=principal.org_id,
            workspace_id=workspace.id,
            document_id=document_id,
            filename=payload.filename,
        )
        document = Document(
            id=document_id,
            org_id=principal.org_id,
            workspace_id=workspace.id,
            title=_stem(payload.filename),
            doc_type="pdf",
            status=DocumentStatus.PENDING_UPLOAD.value,
            tags=[],
            created_by=principal.user_id,
        )
        version = DocumentVersion(
            id=version_id,
            document_id=document_id,
            org_id=principal.org_id,
            s3_key=s3_key,
            sha256=payload.sha256,
            size_bytes=payload.size_bytes,
            page_count=0,
        )
        session.add(document)
        session.add(version)
        await session.flush()
        document.current_version_id = version.id
        await record_audit(
            session,
            org_id=principal.org_id,
            actor_id=principal.user_id,
            action="document.upload_intent",
            target_type="document",
            target_id=str(document_id),
            meta={"size_bytes": payload.size_bytes},
        )

    upload_url = await storage.presign_put(
        key=s3_key, content_type=payload.content_type, ttl=settings.s3_presign_ttl
    )
    logger.info(
        "document_upload_intent",
        document_id=str(document_id),
        org_id=str(principal.org_id),
        size_bytes=payload.size_bytes,
    )
    return UploadIntentResponse(
        document_id=document_id,
        version_id=version_id,
        upload_url=upload_url,
        headers={"Content-Type": payload.content_type},
        expires_in=settings.s3_presign_ttl,
    )


async def commit_upload(
    session: AsyncSession, principal: Principal, document_id: uuid.UUID, sha256: str
) -> DocumentSummary:
    async with tenant_transaction(session, principal.org_id):
        document = await session.get(Document, document_id)
        if document is None or document.deleted_at is not None:
            raise _not_found("Document")
        version = await _current_version(session, document)
        if version is None:
            raise _not_found("Document version")
        if version.sha256 != sha256:
            raise AppError(
                status_code=422,
                title="Checksum mismatch",
                detail="The uploaded file does not match the declared checksum",
                code="checksum_mismatch",
            )
        if document.status != DocumentStatus.PENDING_UPLOAD.value:
            return _summary(document, version)
        key = version.s3_key
        expected_size = version.size_bytes

    actual_size = await storage.head_object(key)
    if actual_size is None:
        raise AppError(
            status_code=400,
            title="Upload not found",
            detail="Upload the file before committing",
            code="upload_missing",
        )
    if actual_size != expected_size:
        raise AppError(
            status_code=400,
            title="Upload size mismatch",
            detail=f"Expected {expected_size} bytes but found {actual_size}",
            code="size_mismatch",
        )

    async with tenant_transaction(session, principal.org_id):
        document = await session.get(Document, document_id)
        if document is None or document.deleted_at is not None:
            raise _not_found("Document")
        version = await _current_version(session, document)
        if document.status == DocumentStatus.PENDING_UPLOAD.value:
            document.status = DocumentStatus.QUEUED.value
            document.updated_at = datetime.now(UTC)
        await record_audit(
            session,
            org_id=principal.org_id,
            actor_id=principal.user_id,
            action="document.upload_committed",
            target_type="document",
            target_id=str(document_id),
        )
        summary = _summary(document, version)

    logger.info(
        "document_upload_committed", document_id=str(document_id), org_id=str(principal.org_id)
    )
    try:
        enqueue_ingest(document_id=document_id, org_id=principal.org_id)
    except Exception:
        logger.warning("ingest_enqueue_failed", document_id=str(document_id), exc_info=True)
    return summary


async def list_documents(
    session: AsyncSession,
    principal: Principal,
    workspace_id: uuid.UUID,
    *,
    status: DocumentStatus | None = None,
    query: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> DocumentList:
    async with tenant_transaction(session, principal.org_id):
        await _load_workspace(session, workspace_id)
        conditions = [
            Document.workspace_id == workspace_id,
            Document.deleted_at.is_(None),
        ]
        if status is not None:
            conditions.append(Document.status == status.value)
        if query:
            conditions.append(Document.title.ilike(f"%{query.strip()}%"))

        total = await session.scalar(select(func.count()).select_from(Document).where(*conditions))
        rows = (
            await session.execute(
                select(Document, DocumentVersion)
                .outerjoin(DocumentVersion, DocumentVersion.id == Document.current_version_id)
                .where(*conditions)
                .order_by(Document.created_at.desc())
                .limit(min(limit, 200))
                .offset(max(offset, 0))
            )
        ).all()
    return DocumentList(
        items=[_summary(document, version) for document, version in rows],
        total=int(total or 0),
        limit=limit,
        offset=offset,
    )


async def get_document(
    session: AsyncSession, principal: Principal, document_id: uuid.UUID
) -> DocumentSummary:
    async with tenant_transaction(session, principal.org_id):
        document = await session.get(Document, document_id)
        if document is None or document.deleted_at is not None:
            raise _not_found("Document")
        version = await _current_version(session, document)
    return _summary(document, version)


async def update_document(
    session: AsyncSession,
    principal: Principal,
    document_id: uuid.UUID,
    payload: DocumentUpdate,
) -> DocumentSummary:
    async with tenant_transaction(session, principal.org_id):
        document = await session.get(Document, document_id)
        if document is None or document.deleted_at is not None:
            raise _not_found("Document")
        if payload.title is not None:
            document.title = payload.title.strip()
        if payload.doc_type is not None:
            document.doc_type = payload.doc_type.strip()
        if payload.tags is not None:
            cleaned = {tag.strip()[:64] for tag in payload.tags if tag.strip()}
            document.tags = sorted(cleaned)
        document.updated_at = datetime.now(UTC)
        version = await _current_version(session, document)
        await record_audit(
            session,
            org_id=principal.org_id,
            actor_id=principal.user_id,
            action="document.updated",
            target_type="document",
            target_id=str(document_id),
        )
        summary = _summary(document, version)
    return summary


async def soft_delete_document(
    session: AsyncSession, principal: Principal, document_id: uuid.UUID
) -> None:
    async with tenant_transaction(session, principal.org_id):
        document = await session.get(Document, document_id)
        if document is None or document.deleted_at is not None:
            raise _not_found("Document")
        document.deleted_at = datetime.now(UTC)
        await record_audit(
            session,
            org_id=principal.org_id,
            actor_id=principal.user_id,
            action="document.deleted",
            target_type="document",
            target_id=str(document_id),
        )
    logger.info("document_soft_deleted", document_id=str(document_id))


async def download_url(
    session: AsyncSession, principal: Principal, document_id: uuid.UUID
) -> DownloadUrlResponse:
    async with tenant_transaction(session, principal.org_id):
        document = await session.get(Document, document_id)
        if document is None or document.deleted_at is not None:
            raise _not_found("Document")
        version = await _current_version(session, document)
        if version is None:
            raise _not_found("Document version")
        key = version.s3_key
        title = document.title
    url = await storage.presign_get(key=key, ttl=DOWNLOAD_TTL)
    filename = f"{title}.pdf" if not title.lower().endswith(".pdf") else title
    return DownloadUrlResponse(url=url, expires_in=DOWNLOAD_TTL, filename=filename)


async def list_pages(
    session: AsyncSession, principal: Principal, document_id: uuid.UUID
) -> DocumentPages:
    async with tenant_transaction(session, principal.org_id):
        document = await session.get(Document, document_id)
        if document is None or document.deleted_at is not None:
            raise _not_found("Document")
        version = await _current_version(session, document)
        if version is None:
            raise _not_found("Document version")
        rows = (
            await session.scalars(
                select(Page).where(Page.version_id == version.id).order_by(Page.page_no)
            )
        ).all()
        pages = [
            PageRead(
                page_no=page.page_no,
                char_count=page.char_count,
                ocr_confidence=page.ocr_confidence,
                width=page.width,
                height=page.height,
                text=page.text,
            )
            for page in rows
        ]
        chunk_count = await session.scalar(
            select(func.count()).select_from(Chunk).where(Chunk.version_id == version.id)
        )
        return DocumentPages(
            document_id=document.id,
            page_count=version.page_count,
            chunk_count=int(chunk_count or 0),
            ocr_used=version.ocr_used,
            pages=pages,
        )


async def request_reprocess(
    session: AsyncSession, principal: Principal, document_id: uuid.UUID
) -> DocumentSummary:
    async with tenant_transaction(session, principal.org_id):
        document = await session.get(Document, document_id)
        if document is None or document.deleted_at is not None:
            raise _not_found("Document")
        if document.status == DocumentStatus.PENDING_UPLOAD.value:
            raise AppError(
                status_code=409,
                title="Upload not committed",
                detail="Finish the upload before reprocessing",
                code="upload_pending",
            )
        document.status = DocumentStatus.QUEUED.value
        document.updated_at = datetime.now(UTC)
        version = await _current_version(session, document)
        await record_audit(
            session,
            org_id=principal.org_id,
            actor_id=principal.user_id,
            action="document.reprocess_requested",
            target_type="document",
            target_id=str(document_id),
        )
        summary = _summary(document, version)

    try:
        enqueue_ingest(document_id=document_id, org_id=principal.org_id)
    except Exception:
        logger.warning("ingest_enqueue_failed", document_id=str(document_id), exc_info=True)
    return summary


async def request_hard_delete(
    session: AsyncSession, principal: Principal, document_id: uuid.UUID
) -> None:
    """Mark the document deleted and queue a permanent purge (vectors, S3, rows)."""
    async with tenant_transaction(session, principal.org_id):
        document = await session.get(Document, document_id)
        if document is None:
            raise _not_found("Document")
        if document.deleted_at is None:
            document.deleted_at = datetime.now(UTC)
        await record_audit(
            session,
            org_id=principal.org_id,
            actor_id=principal.user_id,
            action="document.purge_requested",
            target_type="document",
            target_id=str(document_id),
        )
    try:
        enqueue_purge_document(document_id=document_id, org_id=principal.org_id)
    except Exception:
        logger.warning("purge_enqueue_failed", document_id=str(document_id))


async def purge_document(
    org_id: uuid.UUID,
    document_id: uuid.UUID,
    *,
    vector_store: VectorStore | None = None,
) -> None:
    """Permanently remove vectors, S3 objects and database rows for a document.

    Order: vectors ? object storage ? database, so a retry after a partial
    failure remains safe and idempotent.
    """
    settings = get_settings()
    factory = get_session_factory()
    async with factory() as session, tenant_transaction(session, org_id):
        document = await session.get(Document, document_id)
        if document is None:
            logger.info("purge_document_missing", document_id=str(document_id))
            return
        keys = list(
            (
                await session.scalars(
                    select(DocumentVersion.s3_key).where(
                        DocumentVersion.org_id == org_id,
                        DocumentVersion.document_id == document_id,
                    )
                )
            ).all()
        )

    store: VectorStore | None = vector_store
    if store is None and settings.pinecone_api_key:
        store = get_vector_store(settings)
    if store is not None:
        await store.delete_document(namespace=namespace_for_org(org_id), document_id=document_id)
    else:
        logger.warning("purge_vector_store_skipped", document_id=str(document_id))

    for key in keys:
        await storage.delete_object(key)

    async with factory() as session, tenant_transaction(session, org_id):
        document = await session.get(Document, document_id)
        if document is not None:
            await session.delete(document)
        await record_audit(
            session,
            org_id=org_id,
            actor_id=None,
            action="document.purged",
            target_type="document",
            target_id=str(document_id),
        )
    logger.info("document_purged", document_id=str(document_id), objects=len(keys))

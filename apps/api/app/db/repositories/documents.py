"""Reference tenant-scoped repository: documents."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from app.db.enums import DocumentStatus
from app.db.models.document import Document
from app.db.repositories.base import OrgScopedRepository


class DocumentRepository(OrgScopedRepository[Document]):
    model = Document

    async def create(
        self,
        *,
        workspace_id: uuid.UUID,
        title: str,
        doc_type: str = "other",
        created_by: uuid.UUID | None = None,
        tags: list[str] | None = None,
    ) -> Document:
        document = Document(
            org_id=self.org_id,
            workspace_id=workspace_id,
            title=title,
            doc_type=doc_type,
            status=DocumentStatus.QUEUED.value,
            tags=tags or [],
            created_by=created_by,
        )
        self.add(document)
        return document

    async def get(self, entity_id: uuid.UUID) -> Document | None:
        result = await self.session.execute(
            self.scoped(select(Document)).where(
                Document.id == entity_id, Document.deleted_at.is_(None)
            )
        )
        return result.scalar_one_or_none()

    async def list(
        self,
        *,
        workspace_id: uuid.UUID | None = None,
        status: DocumentStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Document]:
        statement = self.scoped(select(Document)).where(Document.deleted_at.is_(None))
        if workspace_id is not None:
            statement = statement.where(Document.workspace_id == workspace_id)
        if status is not None:
            statement = statement.where(Document.status == status.value)
        result = await self.session.execute(
            statement.order_by(Document.created_at.desc()).limit(limit).offset(offset)
        )
        return list(result.scalars().all())

    async def set_status(self, entity_id: uuid.UUID, status: DocumentStatus) -> None:
        document = await self.get(entity_id)
        if document is None:
            return
        document.status = status.value
        await self.session.flush()

    async def soft_delete(self, entity_id: uuid.UUID) -> bool:
        document = await self.get(entity_id)
        if document is None:
            return False
        document.deleted_at = datetime.now(UTC)
        await self.session.flush()
        return True

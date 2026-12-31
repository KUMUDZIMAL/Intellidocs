"""Tenant-scoped workspace repository."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.db.models.workspace import Workspace
from app.db.repositories.base import OrgScopedRepository


class WorkspaceRepository(OrgScopedRepository[Workspace]):
    model = Workspace

    async def create(self, *, name: str, settings: dict[str, object] | None = None) -> Workspace:
        workspace = Workspace(org_id=self.org_id, name=name, settings=settings or {})
        self.add(workspace)
        return workspace

    async def get(self, entity_id: uuid.UUID) -> Workspace | None:
        result = await self.session.execute(
            self.scoped(select(Workspace)).where(
                Workspace.id == entity_id, Workspace.deleted_at.is_(None)
            )
        )
        return result.scalar_one_or_none()

    async def get_by_name(self, name: str) -> Workspace | None:
        result = await self.session.execute(
            self.scoped(select(Workspace)).where(
                Workspace.name == name, Workspace.deleted_at.is_(None)
            )
        )
        return result.scalar_one_or_none()

    async def list(self, *, limit: int = 100, offset: int = 0) -> list[Workspace]:
        result = await self.session.execute(
            self.scoped(select(Workspace))
            .where(Workspace.deleted_at.is_(None))
            .order_by(Workspace.created_at)
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

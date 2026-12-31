"""Repository primitives.

Repositories are the only layer allowed to issue ORM statements. Tenant-scoped
repositories additionally require an ``org_id`` and filter every query, giving
defense in depth on top of PostgreSQL RLS.
"""

from __future__ import annotations

import uuid
from typing import Any, Generic, TypeVar

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    model: type[ModelT]

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, entity_id: uuid.UUID) -> ModelT | None:
        result = await self.session.execute(select(self.model).where(self.model.id == entity_id))  # type: ignore[attr-defined]
        return result.scalar_one_or_none()

    def add(self, entity: ModelT) -> ModelT:
        self.session.add(entity)
        return entity

    async def delete(self, entity: ModelT) -> None:
        await self.session.delete(entity)


class OrgScopedRepository(BaseRepository[ModelT]):
    """A repository whose every query is restricted to one organization."""

    def __init__(self, session: AsyncSession, org_id: uuid.UUID) -> None:
        super().__init__(session)
        self.org_id = org_id

    def scoped(self, statement: Select[Any]) -> Select[Any]:
        return statement.where(self.model.org_id == self.org_id)  # type: ignore[attr-defined]

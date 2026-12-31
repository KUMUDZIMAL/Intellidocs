"""Organization repository (tenant root, not org-scoped itself)."""

from __future__ import annotations

from sqlalchemy import select

from app.db.enums import PlanTier
from app.db.models.organization import Organization
from app.db.repositories.base import BaseRepository


class OrganizationRepository(BaseRepository[Organization]):
    model = Organization

    async def create(self, *, name: str, slug: str, plan: PlanTier = PlanTier.FREE) -> Organization:
        org = Organization(name=name, slug=slug, plan=plan.value)
        self.add(org)
        return org

    async def get_by_slug(self, slug: str) -> Organization | None:
        result = await self.session.execute(
            select(Organization).where(Organization.slug == slug, Organization.deleted_at.is_(None))
        )
        return result.scalar_one_or_none()

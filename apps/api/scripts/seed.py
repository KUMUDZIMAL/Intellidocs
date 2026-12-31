"""Idempotent development seed: one organization, owner user and workspace.

Run with the owner connection (defaults to Settings.database_url):

    python scripts/seed.py
"""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.enums import OrgRole, PlanTier, SubscriptionStatus, UserStatus
from app.db.models.membership import Membership
from app.db.models.organization import Organization
from app.db.models.usage import Subscription
from app.db.models.user import User
from app.db.models.workspace import Workspace
from app.services.usage import PLAN_LIMITS
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

ORG_SLUG = "acme-advisory"
USER_EMAIL = "demo@intellidocs.app"
DEMO_PASSWORD = os.getenv("SEED_DEMO_PASSWORD", "DemoPassword123")


async def seed() -> None:
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    try:
        async with factory() as session:
            existing = await session.scalar(
                select(Organization).where(Organization.slug == ORG_SLUG)
            )
            if existing is not None:
                print(f"Seed already applied (org {ORG_SLUG} exists)")
                return

            org = Organization(name="Acme Advisory", slug=ORG_SLUG, plan=PlanTier.TEAM.value)
            session.add(org)
            await session.flush()

            user = User(
                email=USER_EMAIL,
                name="Demo User",
                password_hash=hash_password(DEMO_PASSWORD),
                status=UserStatus.ACTIVE.value,
                email_verified_at=datetime.now(UTC),
            )
            session.add(user)
            await session.flush()

            session.add(Membership(org_id=org.id, user_id=user.id, role=OrgRole.OWNER.value))
            workspace = Workspace(org_id=org.id, name="General")
            session.add(workspace)
            session.add(
                Subscription(
                    org_id=org.id,
                    plan=PlanTier.TEAM.value,
                    status=SubscriptionStatus.ACTIVE.value,
                    limits=dict(PLAN_LIMITS["team"]),
                )
            )
            await session.commit()
            print(f"Seeded org={org.id} user={user.id} workspace={workspace.id}")
            print(f"Demo login: {USER_EMAIL} / {DEMO_PASSWORD}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())

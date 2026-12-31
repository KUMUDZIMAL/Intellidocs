"""Versioned API router (v1)."""

from fastapi import APIRouter

from app.api.v1.analytics import router as analytics_router
from app.api.v1.auth import router as auth_router
from app.api.v1.billing import router as billing_router
from app.api.v1.chat import router as chat_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.documents import router as documents_router
from app.api.v1.google import router as google_router
from app.api.v1.intelligence import router as intelligence_router
from app.api.v1.meta import router as meta_router
from app.api.v1.organizations import router as organizations_router
from app.api.v1.reports import router as reports_router
from app.api.v1.search import router as search_router

api_router = APIRouter()
api_router.include_router(meta_router)
api_router.include_router(analytics_router)
api_router.include_router(auth_router)
api_router.include_router(google_router)
api_router.include_router(organizations_router)
api_router.include_router(dashboard_router)
api_router.include_router(documents_router)
api_router.include_router(chat_router)
api_router.include_router(search_router)
api_router.include_router(intelligence_router)
api_router.include_router(reports_router)
api_router.include_router(billing_router)

__all__ = ["api_router"]

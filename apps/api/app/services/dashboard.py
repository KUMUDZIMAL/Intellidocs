"""Aggregated dashboard overview for a student's academic projects."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import Principal
from app.db.enums import JobStatus
from app.db.models.conversation import Conversation
from app.db.models.document import Document
from app.db.models.intelligence import Comparison, Extraction
from app.db.models.report import Report
from app.db.models.retrieval_event import RetrievalEvent
from app.db.models.workspace import Workspace
from app.db.tenant import tenant_transaction
from app.schemas.dashboard import (
    DashboardComparison,
    DashboardConversation,
    DashboardDocument,
    DashboardProject,
    DashboardReport,
    DashboardResponse,
    DashboardSearch,
    DashboardStats,
)

_PROCESSING_STATUSES = ("pending_upload", "queued", "parsing", "parsed", "embedding")


async def dashboard_overview(session: AsyncSession, principal: Principal) -> DashboardResponse:
    org_id = principal.org_id
    async with tenant_transaction(session, org_id):
        workspaces = list(
            (
                await session.scalars(
                    select(Workspace)
                    .where(Workspace.org_id == org_id, Workspace.deleted_at.is_(None))
                    .order_by(Workspace.created_at.desc())
                )
            ).all()
        )

        document_counts = (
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
        conversation_counts = (
            await session.execute(
                select(Conversation.workspace_id, func.count(Conversation.id))
                .where(Conversation.org_id == org_id, Conversation.deleted_at.is_(None))
                .group_by(Conversation.workspace_id)
            )
        ).all()
        comparison_counts = (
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
        report_counts = (
            await session.execute(
                select(Report.workspace_id, func.count(Report.id))
                .where(Report.org_id == org_id, Report.workspace_id.is_not(None))
                .group_by(Report.workspace_id)
            )
        ).all()

        documents_total = int(
            await session.scalar(
                select(func.count(Document.id)).where(
                    Document.org_id == org_id, Document.deleted_at.is_(None)
                )
            )
            or 0
        )
        ready_total = int(
            await session.scalar(
                select(func.count(Document.id)).where(
                    Document.org_id == org_id,
                    Document.deleted_at.is_(None),
                    Document.status == "ready",
                )
            )
            or 0
        )
        processing_total = int(
            await session.scalar(
                select(func.count(Document.id)).where(
                    Document.org_id == org_id,
                    Document.deleted_at.is_(None),
                    Document.status.in_(_PROCESSING_STATUSES),
                )
            )
            or 0
        )
        conversations_total = int(
            await session.scalar(
                select(func.count(Conversation.id)).where(
                    Conversation.org_id == org_id, Conversation.deleted_at.is_(None)
                )
            )
            or 0
        )
        comparisons_total = int(
            await session.scalar(
                select(func.count(Comparison.id)).where(Comparison.org_id == org_id)
            )
            or 0
        )
        extractions_total = int(
            await session.scalar(
                select(func.count(Extraction.id)).where(Extraction.org_id == org_id)
            )
            or 0
        )
        reports_total = int(
            await session.scalar(select(func.count(Report.id)).where(Report.org_id == org_id)) or 0
        )
        searches_total = int(
            await session.scalar(
                select(func.count(RetrievalEvent.id)).where(RetrievalEvent.org_id == org_id)
            )
            or 0
        )

        recent_document_rows = (
            await session.execute(
                select(Document, Workspace.name)
                .join(Workspace, Workspace.id == Document.workspace_id)
                .where(Document.org_id == org_id, Document.deleted_at.is_(None))
                .order_by(Document.created_at.desc())
                .limit(6)
            )
        ).all()
        recent_conversation_rows = (
            await session.execute(
                select(Conversation, Workspace.name)
                .join(Workspace, Workspace.id == Conversation.workspace_id)
                .where(Conversation.org_id == org_id, Conversation.deleted_at.is_(None))
                .order_by(Conversation.updated_at.desc())
                .limit(5)
            )
        ).all()
        recent_comparison_rows = (
            await session.execute(
                select(Comparison, Workspace.name)
                .outerjoin(Workspace, Workspace.id == Comparison.workspace_id)
                .where(Comparison.org_id == org_id)
                .order_by(Comparison.created_at.desc())
                .limit(5)
            )
        ).all()
        recent_report_rows = (
            await session.execute(
                select(Report, Workspace.name)
                .outerjoin(Workspace, Workspace.id == Report.workspace_id)
                .where(Report.org_id == org_id)
                .order_by(Report.created_at.desc())
                .limit(5)
            )
        ).all()
        recent_search_rows = (
            await session.execute(
                select(RetrievalEvent, Workspace.name)
                .join(Workspace, Workspace.id == RetrievalEvent.workspace_id)
                .where(RetrievalEvent.org_id == org_id)
                .order_by(RetrievalEvent.created_at.desc())
                .limit(5)
            )
        ).all()

    documents_by_workspace = {
        row[0]: (int(row[1] or 0), int(row[2] or 0)) for row in document_counts
    }
    conversations_by_workspace = {row[0]: int(row[1] or 0) for row in conversation_counts}
    comparisons_by_workspace = {row[0]: int(row[1] or 0) for row in comparison_counts}
    reports_by_workspace = {row[0]: int(row[1] or 0) for row in report_counts}

    projects = [
        DashboardProject(
            id=workspace.id,
            name=workspace.name,
            description=workspace.description,
            created_at=workspace.created_at,
            updated_at=workspace.updated_at,
            document_count=documents_by_workspace.get(workspace.id, (0, 0))[0],
            ready_count=documents_by_workspace.get(workspace.id, (0, 0))[1],
            conversation_count=conversations_by_workspace.get(workspace.id, 0),
            comparison_count=comparisons_by_workspace.get(workspace.id, 0),
            report_count=reports_by_workspace.get(workspace.id, 0),
        )
        for workspace in workspaces
    ]

    return DashboardResponse(
        stats=DashboardStats(
            projects=len(workspaces),
            documents=documents_total,
            ready_documents=ready_total,
            processing_documents=processing_total,
            conversations=conversations_total,
            comparisons=comparisons_total,
            extractions=extractions_total,
            reports=reports_total,
            searches=searches_total,
        ),
        projects=projects[:6],
        recent_documents=[
            DashboardDocument(
                id=document.id,
                title=document.title,
                workspace_id=document.workspace_id,
                workspace_name=name,
                status=document.status,
                updated_at=document.updated_at,
            )
            for document, name in recent_document_rows
        ],
        recent_conversations=[
            DashboardConversation(
                id=conversation.id,
                title=conversation.title,
                workspace_id=conversation.workspace_id,
                workspace_name=name,
                updated_at=conversation.updated_at,
            )
            for conversation, name in recent_conversation_rows
        ],
        recent_comparisons=[
            DashboardComparison(
                id=comparison.id,
                workspace_id=comparison.workspace_id,
                workspace_name=name or "Unassigned",
                aspects=list(comparison.aspects or []),
                status=comparison.status,
                created_at=comparison.created_at,
            )
            for comparison, name in recent_comparison_rows
        ],
        recent_reports=[
            DashboardReport(
                id=report.id,
                title=report.title,
                kind=report.kind,
                workspace_id=report.workspace_id,
                workspace_name=name or "Unassigned",
                status=report.status,
                created_at=report.created_at,
            )
            for report, name in recent_report_rows
        ],
        recent_searches=[
            DashboardSearch(
                id=event.id,
                query=event.query,
                workspace_id=event.workspace_id,
                workspace_name=name,
                result_count=event.result_count,
                created_at=event.created_at,
            )
            for event, name in recent_search_rows
        ],
    )

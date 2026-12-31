"""Conversation CRUD and the chat turn orchestrator (LangGraph)."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.checkpointer import get_checkpointer
from app.agents.graph import ChatDeps, build_graph
from app.auth.audit import record_audit
from app.auth.deps import Principal
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.enums import UsageKind
from app.db.models.chunk import Chunk
from app.db.models.citation import MessageCitation
from app.db.models.conversation import Conversation, Message
from app.db.models.document import Document
from app.db.models.workspace import Workspace
from app.db.tenant import tenant_transaction
from app.schemas.chat import (
    ChatTurnResponse,
    CitationRead,
    ConversationCreate,
    ConversationDetail,
    ConversationSummary,
    MessageRead,
)
from app.schemas.search import SearchFilters, SearchRequest
from app.services.llm import generate_json
from app.services.parsing import estimate_tokens
from app.services.search import _strip_inline_citations, hybrid_search
from app.services.usage import check_quota_in_transaction, record_usage_safe

logger = structlog.get_logger(__name__)

Emit = Callable[[dict[str, Any]], Awaitable[None]]


class TurnCancelled(Exception):
    """Raised when the client stops a turn before it is persisted."""


def _summary(conversation: Conversation) -> ConversationSummary:
    return ConversationSummary(
        id=conversation.id,
        workspace_id=conversation.workspace_id,
        title=conversation.title,
        doc_scope=list(conversation.doc_scope or []),
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


async def create_conversation(
    session: AsyncSession,
    principal: Principal,
    workspace_id: uuid.UUID,
    payload: ConversationCreate,
) -> ConversationSummary:
    async with tenant_transaction(session, principal.org_id):
        workspace = await session.get(Workspace, workspace_id)
        if workspace is None or workspace.deleted_at is not None:
            raise AppError(status_code=404, title="Workspace not found", code="not_found")
        conversation = Conversation(
            org_id=principal.org_id,
            workspace_id=workspace_id,
            user_id=principal.user_id,
            title=(payload.title or "New chat")[:300],
            doc_scope=payload.document_ids,
        )
        session.add(conversation)
        await session.flush()
        await record_audit(
            session,
            org_id=principal.org_id,
            actor_id=principal.user_id,
            action="conversation.created",
            target_type="conversation",
            target_id=str(conversation.id),
        )
        return _summary(conversation)


async def list_conversations(
    session: AsyncSession, principal: Principal, workspace_id: uuid.UUID
) -> list[ConversationSummary]:
    async with tenant_transaction(session, principal.org_id):
        rows = (
            await session.scalars(
                select(Conversation)
                .where(
                    Conversation.workspace_id == workspace_id,
                    Conversation.deleted_at.is_(None),
                )
                .order_by(Conversation.updated_at.desc())
                .limit(100)
            )
        ).all()
        return [_summary(row) for row in rows]


async def _load_citations(
    session: AsyncSession, message_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[CitationRead]]:
    if not message_ids:
        return {}
    rows = (
        await session.execute(
            select(MessageCitation, Chunk, Document)
            .outerjoin(Chunk, Chunk.id == MessageCitation.chunk_id)
            .outerjoin(Document, Document.current_version_id == Chunk.version_id)
            .where(MessageCitation.message_id.in_(message_ids))
            .order_by(MessageCitation.created_at)
        )
    ).all()
    grouped: dict[uuid.UUID, list[CitationRead]] = {}
    for citation, _chunk, document in rows:
        grouped.setdefault(citation.message_id, []).append(
            CitationRead(
                chunk_id=citation.chunk_id,
                document_id=document.id if document else None,
                document_title=document.title if document else None,
                page_no=citation.page_no,
                quote=citation.quote,
                verified=citation.verified,
                score=citation.score,
            )
        )
    return grouped


async def get_conversation(
    session: AsyncSession, principal: Principal, conversation_id: uuid.UUID
) -> ConversationDetail:
    async with tenant_transaction(session, principal.org_id):
        conversation = await session.get(Conversation, conversation_id)
        if conversation is None or conversation.deleted_at is not None:
            raise AppError(status_code=404, title="Conversation not found", code="not_found")
        messages = (
            await session.scalars(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.created_at)
            )
        ).all()
        citations = await _load_citations(session, [message.id for message in messages])
        summary = _summary(conversation)
    return ConversationDetail(
        **summary.model_dump(),
        messages=[
            MessageRead(
                id=message.id,
                role=message.role,
                content=message.content,
                created_at=message.created_at,
                token_usage=message.token_usage or {},
                citations=citations.get(message.id, []),
            )
            for message in messages
        ],
    )


async def delete_conversation(
    session: AsyncSession, principal: Principal, conversation_id: uuid.UUID
) -> None:
    async with tenant_transaction(session, principal.org_id):
        conversation = await session.get(Conversation, conversation_id)
        if conversation is None or conversation.deleted_at is not None:
            raise AppError(status_code=404, title="Conversation not found", code="not_found")
        conversation.deleted_at = datetime.now(UTC)
        await record_audit(
            session,
            org_id=principal.org_id,
            actor_id=principal.user_id,
            action="conversation.deleted",
            target_type="conversation",
            target_id=str(conversation.id),
        )


def _prompt(
    question: str,
    history: list[dict[str, str]],
    evidence: list[dict[str, Any]],
    feedback: str | None,
) -> str:
    sources = "\n\n".join(
        f"[S{index}] ({item['document_title']}, page {item['page_start']})\n"
        f"{str(item['text'])[:1400]}"
        for index, item in enumerate(evidence, start=1)
    )
    history_block = "\n".join(f"{item['role']}: {item['content'][:400]}" for item in history[-6:])
    return (
        "You are IntelliDocs, an academic study assistant helping students and researchers "
        "understand documents. Answer ONLY from the numbered sources.\n"
        "Rules:\n"
        "- Reference sources ONLY in the citations array, one entry per factual claim.\n"
        "- Do NOT put [S1], [S2, S4], [1], (Source 1) or any other citation markers inside the "
        "answer text; write clean prose for a human reader.\n"
        "- If the user asks for simpler language, explain clearly in plain words while staying "
        "grounded in the sources.\n"
        "- Quotes must be copied verbatim from the source (max 40 words).\n"
        "- If the sources do not answer, set insufficient_evidence to true.\n"
        'Return JSON: {"answer": string, "citations": [{"source": 1, "quote": "..."}], '
        '"insufficient_evidence": false}\n\n'
        f"Conversation so far:\n{history_block or '(none)'}\n\n"
        f"Sources:\n{sources}\n\n"
        f"Question: {question}\n" + (f"\nCorrection: {feedback}\n" if feedback else "")
    )


async def answer_question(
    question: str,
    history: list[dict[str, str]],
    evidence: list[dict[str, Any]],
    feedback: str | None,
    settings: Settings,
) -> dict[str, Any] | None:
    return await generate_json(
        prompt=_prompt(question, history, evidence, feedback), settings=settings
    )


async def build_dependencies(
    session: AsyncSession,
    principal: Principal,
    workspace_id: uuid.UUID,
    settings: Settings,
    document_scope: list[uuid.UUID] | None = None,
) -> ChatDeps:
    scope = list(document_scope or [])

    async def retrieve(question: str, history: list[dict[str, str]]) -> list[dict[str, Any]]:
        response = await hybrid_search(
            session,
            principal,
            workspace_id,
            SearchRequest(
                query=question,
                top_k=settings.chat_top_k,
                filters=SearchFilters(document_ids=scope) if scope else None,
            ),
        )
        return [
            {
                "chunk_id": str(hit.chunk_id),
                "document_id": str(hit.document_id),
                "document_title": hit.document_title,
                "page_start": hit.page_start,
                "page_end": hit.page_end,
                "section": hit.section,
                "text": hit.text,
                "score": hit.score,
            }
            for hit in response.results
        ]

    async def answer(
        question: str,
        history: list[dict[str, str]],
        evidence: list[dict[str, Any]],
        feedback: str | None,
    ) -> dict[str, Any] | None:
        return await answer_question(question, history, evidence, feedback, settings)

    async def condense(question: str, history: list[dict[str, str]]) -> str:
        if not settings.gemini_api_key:
            return question
        transcript = "\n".join(
            f"{item['role']}: {item['content'][:300]}"
            for item in history[-6:]
            if item["role"] != "system"
        )
        if not transcript:
            return question
        prompt = (
            "Rewrite the user's follow-up question into a standalone search query for "
            "document retrieval. Keep entities, dates and figures. Return JSON "
            '{"query": string}.\n\n'
            f"Conversation so far:\n{transcript}\n\nFollow-up: {question}"
        )
        data = await generate_json(prompt=prompt, settings=settings, temperature=0.0)
        if data and isinstance(data.get("query"), str) and str(data["query"]).strip():
            return str(data["query"]).strip()[:500]
        return question

    return ChatDeps(
        retrieve=retrieve,
        answer=answer,
        condense=condense,
        grounding_threshold=settings.chat_grounding_threshold,
        can_repair=bool(settings.gemini_api_key),
    )


async def _maybe_summarize(
    session: AsyncSession, principal: Principal, conversation_id: uuid.UUID, settings: Settings
) -> None:
    """Roll older turns into conversation.summary when the thread gets long."""
    if not settings.gemini_api_key:
        return
    try:
        async with tenant_transaction(session, principal.org_id):
            conversation = await session.get(Conversation, conversation_id)
            messages = list(
                (
                    await session.scalars(
                        select(Message)
                        .where(Message.conversation_id == conversation_id)
                        .order_by(Message.created_at)
                    )
                ).all()
            )
            if conversation is None or len(messages) <= 14:
                return
            older = messages[:-6]
            transcript = "\n".join(f"{message.role}: {message.content[:400]}" for message in older)
        data = await generate_json(
            prompt=(
                "Summarize this document-Q&A history in at most 150 words, preserving "
                'figures and document names. Return JSON {"summary": string}.\n\n'
                f"{transcript}"
            ),
            settings=settings,
            temperature=0.0,
        )
        if not data or not isinstance(data.get("summary"), str):
            return
        summary = str(data["summary"]).strip()[:2000]
        async with tenant_transaction(session, principal.org_id):
            conversation = await session.get(Conversation, conversation_id)
            if conversation is not None:
                conversation.summary = summary
    except Exception:
        logger.warning("chat_summary_failed", conversation_id=str(conversation_id), exc_info=True)


async def run_turn(
    session: AsyncSession,
    principal: Principal,
    conversation_id: uuid.UUID,
    content: str,
    emit: Emit,
    *,
    deps: ChatDeps | None = None,
    question: str | None = None,
    persist_user: bool = True,
    cancel_event: asyncio.Event | None = None,
) -> ChatTurnResponse:
    settings = get_settings()

    async with tenant_transaction(session, principal.org_id):
        conversation = await session.get(Conversation, conversation_id)
        if conversation is None or conversation.deleted_at is not None:
            raise AppError(status_code=404, title="Conversation not found", code="not_found")
        previous = (
            await session.scalars(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.created_at.desc())
                .limit(settings.chat_history_turns * 2)
            )
        ).all()
        history = [
            {"role": message.role, "content": message.content} for message in reversed(previous)
        ]
        if conversation.summary:
            history.insert(
                0,
                {"role": "system", "content": f"Summary of earlier turns: {conversation.summary}"},
            )
        await check_quota_in_transaction(
            session, org_id=principal.org_id, metric=UsageKind.LLM_TOKENS
        )
        await check_quota_in_transaction(session, org_id=principal.org_id, metric=UsageKind.QUERIES)
        if persist_user:
            session.add(
                Message(
                    conversation_id=conversation_id,
                    org_id=principal.org_id,
                    role="user",
                    content=content,
                )
            )
            if conversation.title == "New chat":
                conversation.title = content[:80]
        conversation.updated_at = datetime.now(UTC)
        workspace_id = conversation.workspace_id
        document_scope = list(conversation.doc_scope or [])

    effective_question = question or content
    if deps is None:
        deps = await build_dependencies(
            session, principal, workspace_id, settings, document_scope=document_scope
        )

    def check_cancel() -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise TurnCancelled()

    await emit({"type": "status", "node": "supervisor"})
    checkpointer = await get_checkpointer(settings)
    graph = build_graph(deps, checkpointer)
    await emit({"type": "status", "node": "condense"})
    final = await graph.ainvoke(
        {"question": effective_question, "history": history, "attempts": 0},
        config={"configurable": {"thread_id": str(conversation_id)}},
    )
    check_cancel()
    await emit({"type": "status", "node": "verify"})

    answer = _strip_inline_citations(str(final.get("answer") or ""))
    citations = final.get("citations", [])
    grounding = float(final.get("grounding") or 0.0)
    verified = bool(final.get("verified"))
    insufficient = bool(final.get("insufficient_evidence"))
    mode = str(final.get("mode") or "llm")

    words = answer.split()
    for start in range(0, len(words), 12):
        check_cancel()
        await emit({"type": "token", "text": " ".join(words[start : start + 12]) + " "})
    check_cancel()
    await emit(
        {
            "type": "citations",
            "citations": citations,
            "grounding": grounding,
            "verified": verified,
            "insufficient_evidence": insufficient,
        }
    )
    check_cancel()

    async with tenant_transaction(session, principal.org_id):
        assistant = Message(
            conversation_id=conversation_id,
            org_id=principal.org_id,
            role="assistant",
            content=answer,
            token_usage={
                "mode": mode,
                "grounding": round(grounding, 3),
                "verified": verified,
            },
        )
        session.add(assistant)
        await session.flush()
        for citation in citations:
            session.add(
                MessageCitation(
                    message_id=assistant.id,
                    chunk_id=uuid.UUID(str(citation["chunk_id"]))
                    if citation.get("chunk_id")
                    else None,
                    org_id=principal.org_id,
                    page_no=citation.get("page_no"),
                    quote=str(citation.get("quote", "")),
                    verified=bool(citation.get("verified")),
                    score=grounding,
                )
            )
        conversation = await session.get(Conversation, conversation_id)
        if conversation is not None:
            conversation.updated_at = datetime.now(UTC)
        await record_audit(
            session,
            org_id=principal.org_id,
            actor_id=principal.user_id,
            action="chat.turn",
            target_type="conversation",
            target_id=str(conversation_id),
            meta={"mode": mode, "grounding": round(grounding, 3)},
        )
        message = MessageRead(
            id=assistant.id,
            role="assistant",
            content=answer,
            created_at=assistant.created_at,
            token_usage=assistant.token_usage or {},
            citations=[
                CitationRead(
                    chunk_id=uuid.UUID(str(item["chunk_id"])) if item.get("chunk_id") else None,
                    document_id=uuid.UUID(str(item["document_id"]))
                    if item.get("document_id")
                    else None,
                    document_title=item.get("document_title"),
                    page_no=item.get("page_no"),
                    quote=str(item.get("quote", "")),
                    verified=bool(item.get("verified")),
                    score=grounding,
                )
                for item in citations
            ],
        )

    evidence_text = " ".join(str(item.get("text", "")) for item in final.get("evidence", []))
    history_text = " ".join(str(item.get("content", "")) for item in history)
    estimated_tokens = (
        estimate_tokens(effective_question)
        + estimate_tokens(evidence_text)
        + estimate_tokens(history_text)
        + estimate_tokens(answer)
    )
    await record_usage_safe(
        session,
        org_id=principal.org_id,
        user_id=principal.user_id,
        kind=UsageKind.LLM_TOKENS,
        qty=estimated_tokens,
        meta={"mode": mode, "conversation_id": str(conversation_id)},
    )
    await record_usage_safe(
        session,
        org_id=principal.org_id,
        user_id=principal.user_id,
        kind=UsageKind.QUERIES,
        qty=1,
        meta={"source": "chat"},
    )
    await emit({"type": "done", "message": message.model_dump(mode="json")})
    await _maybe_summarize(session, principal, conversation_id, settings)
    logger.info(
        "chat_turn_complete",
        conversation_id=str(conversation_id),
        mode=mode,
        grounding=grounding,
        verified=verified,
    )
    return ChatTurnResponse(message=message)


async def regenerate_turn(
    session: AsyncSession,
    principal: Principal,
    conversation_id: uuid.UUID,
    emit: Emit,
) -> ChatTurnResponse:
    """Answer the last user question again, replacing the previous assistant reply."""
    async with tenant_transaction(session, principal.org_id):
        conversation = await session.get(Conversation, conversation_id)
        if conversation is None or conversation.deleted_at is not None:
            raise AppError(status_code=404, title="Conversation not found", code="not_found")
        last_user = await session.scalar(
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.role == "user",
            )
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        if last_user is None:
            raise AppError(
                status_code=409,
                title="Nothing to regenerate",
                detail="Ask a question first",
                code="no_question",
            )
        last_assistant = await session.scalar(
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.role == "assistant",
            )
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        if last_assistant is not None and last_assistant.created_at >= last_user.created_at:
            await session.delete(last_assistant)
        question = last_user.content

    return await run_turn(
        session,
        principal,
        conversation_id,
        question,
        emit,
        question=question,
        persist_user=False,
    )

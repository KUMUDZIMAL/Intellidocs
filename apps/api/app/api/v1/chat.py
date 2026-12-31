"""Conversation and chat REST routes."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import PrincipalDep, csrf_protect
from app.core.config import get_settings
from app.core.deps import get_session
from app.core.rate_limit import enforce_rate_limit
from app.schemas.chat import (
    ChatTurnRequest,
    ChatTurnResponse,
    ConversationCreate,
    ConversationDetail,
    ConversationSummary,
)
from app.services import chat as chat_service

router = APIRouter(tags=["chat"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def _discard(event: dict[str, object]) -> None:
    return None


@router.post(
    "/workspaces/{workspace_id}/conversations",
    response_model=ConversationSummary,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(csrf_protect)],
)
async def create_conversation(
    workspace_id: uuid.UUID,
    body: ConversationCreate,
    principal: PrincipalDep,
    session: SessionDep,
) -> ConversationSummary:
    return await chat_service.create_conversation(session, principal, workspace_id, body)


@router.get(
    "/workspaces/{workspace_id}/conversations",
    response_model=list[ConversationSummary],
)
async def list_conversations(
    workspace_id: uuid.UUID, principal: PrincipalDep, session: SessionDep
) -> list[ConversationSummary]:
    return await chat_service.list_conversations(session, principal, workspace_id)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    conversation_id: uuid.UUID, principal: PrincipalDep, session: SessionDep
) -> ConversationDetail:
    return await chat_service.get_conversation(session, principal, conversation_id)


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[Depends(csrf_protect)],
)
async def delete_conversation(
    conversation_id: uuid.UUID, principal: PrincipalDep, session: SessionDep
) -> Response:
    await chat_service.delete_conversation(session, principal, conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=ChatTurnResponse,
    dependencies=[Depends(csrf_protect)],
    summary="Synchronous chat turn (WebSocket is preferred for streaming)",
)
async def post_message(
    conversation_id: uuid.UUID,
    body: ChatTurnRequest,
    principal: PrincipalDep,
    session: SessionDep,
) -> ChatTurnResponse:
    await enforce_rate_limit(
        bucket="chat",
        identifier=f"{principal.org_id}:{principal.user_id}",
        limit=get_settings().chat_rate_limit_per_min,
        window_seconds=60,
    )
    discard: Callable[[dict[str, object]], Awaitable[None]] = _discard
    return await chat_service.run_turn(session, principal, conversation_id, body.content, discard)


@router.post(
    "/conversations/{conversation_id}/regenerate",
    response_model=ChatTurnResponse,
    dependencies=[Depends(csrf_protect)],
    summary="Answer the last user question again",
)
async def regenerate(
    conversation_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> ChatTurnResponse:
    await enforce_rate_limit(
        bucket="chat",
        identifier=f"{principal.org_id}:{principal.user_id}",
        limit=get_settings().chat_rate_limit_per_min,
        window_seconds=60,
    )
    return await chat_service.regenerate_turn(session, principal, conversation_id, _discard)

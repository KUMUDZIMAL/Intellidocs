"""WebSocket chat endpoint with streamed status, tokens, citations and stop."""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

import structlog
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.auth.deps import Principal
from app.auth.sessions import session_is_active
from app.core.security import decode_token
from app.db.enums import OrgRole
from app.db.models.conversation import Conversation
from app.db.session import get_session_factory
from app.db.tenant import tenant_transaction
from app.services.chat import TurnCancelled, run_turn

logger = structlog.get_logger(__name__)

router = APIRouter()

ROLE_RANK = {
    OrgRole.MEMBER.value: 1,
    OrgRole.ADMIN.value: 2,
    OrgRole.OWNER.value: 3,
}


async def _principal_from_socket(websocket: WebSocket) -> Principal | None:
    token = websocket.cookies.get("id_access") or websocket.query_params.get("token")
    if not token:
        return None
    try:
        claims = decode_token(token, expected_type="access")
        session_id = str(claims["sid"])
        if not await session_is_active(session_id):
            return None
        role = str(claims["role"])
        if role not in ROLE_RANK:
            return None
        return Principal(
            user_id=uuid.UUID(str(claims["sub"])),
            org_id=uuid.UUID(str(claims["org"])),
            role=role,
            session_id=session_id,
            via_cookie=True,
        )
    except Exception:
        return None


async def _conversation_exists(principal: Principal, conversation_id: uuid.UUID) -> bool:
    factory = get_session_factory()
    async with factory() as session, tenant_transaction(session, principal.org_id):
        row = await session.scalar(
            select(Conversation.id).where(
                Conversation.id == conversation_id,
                Conversation.deleted_at.is_(None),
            )
        )
    return row is not None


@router.websocket("/ws/chat/{conversation_id}")
async def chat_socket(websocket: WebSocket, conversation_id: uuid.UUID) -> None:
    principal = await _principal_from_socket(websocket)
    if principal is None:
        await websocket.close(code=4401)
        return
    if not await _conversation_exists(principal, conversation_id):
        await websocket.close(code=4404)
        return

    await websocket.accept()
    factory = get_session_factory()

    async def emit(event: dict[str, Any]) -> None:
        await websocket.send_json(event)

    async with factory() as session:
        pending: list[dict[str, Any]] = []
        try:
            while True:
                payload = pending.pop(0) if pending else await websocket.receive_json()
                content = str(payload.get("content") or "").strip()[:4000]
                if not content:
                    await websocket.send_json(
                        {"type": "error", "detail": "Message content is required"}
                    )
                    continue

                cancel_event = asyncio.Event()
                task = asyncio.create_task(
                    run_turn(
                        session,
                        principal,
                        conversation_id,
                        content,
                        emit,
                        cancel_event=cancel_event,
                    )
                )
                while not task.done():
                    try:
                        incoming = await asyncio.wait_for(websocket.receive_json(), timeout=0.2)
                    except TimeoutError:
                        continue
                    except WebSocketDisconnect:
                        cancel_event.set()
                        break
                    if incoming.get("type") == "stop" or incoming.get("stop"):
                        cancel_event.set()
                    else:
                        pending.append(incoming)

                try:
                    await task
                except TurnCancelled:
                    await websocket.send_json({"type": "stopped"})
                except Exception:
                    logger.exception("chat_socket_turn_failed")
                    await websocket.send_json(
                        {"type": "error", "detail": "The assistant could not answer that."}
                    )
        except WebSocketDisconnect:
            logger.info("chat_socket_disconnected", conversation_id=str(conversation_id))

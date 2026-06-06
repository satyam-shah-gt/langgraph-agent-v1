"""Session inspection routes."""
from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import CurrentUserDep
from app.logging_config import get_logger
from app.models import ConversationSession, Message
from app.schemas import HistoryResponse, MessageOut, SessionStateResponse
from app.services import runtime

router = APIRouter(prefix="/sessions", tags=["sessions"])
log = get_logger(__name__)


@router.get("/{session_id}/history", response_model=HistoryResponse)
async def get_history(
    session_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user=CurrentUserDep,
) -> HistoryResponse:
    conv = await session.scalar(
        select(ConversationSession).where(
            ConversationSession.id == session_id,
            ConversationSession.user_id == current_user.id,
        )
    )
    if conv is None:
        raise HTTPException(status_code=404, detail="Session not found")
    rows = await session.scalars(
        select(Message).where(Message.session_id == session_id).order_by(Message.created_at)
    )
    messages = [
        MessageOut(
            id=m.id,
            role=m.role,
            content=m.content,
            created_at=m.created_at,
        )
        for m in rows
    ]
    log.info("session history", extra={"session_id": str(session_id), "msgs": len(messages)})
    return HistoryResponse(session_id=conv.id, messages=messages)


@router.get("/{session_id}/state", response_model=SessionStateResponse)
async def get_state(
    session_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user=CurrentUserDep,
) -> SessionStateResponse:
    conv = await session.scalar(
        select(ConversationSession).where(
            ConversationSession.id == session_id,
            ConversationSession.user_id == current_user.id,
        )
    )
    if conv is None:
        raise HTTPException(status_code=404, detail="Session not found")

    config = {"configurable": {"thread_id": conv.thread_id}}
    state = await runtime.graph.aget_state(config)
    log.info("session state fetched", extra={"session_id": str(session_id), "thread_id": conv.thread_id})
    return SessionStateResponse(
        session_id=conv.id,
        thread_id=conv.thread_id,
        state=dict(state.values or {}),
    )

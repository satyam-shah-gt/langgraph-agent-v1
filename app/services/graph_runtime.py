"""Service that owns the compiled LangGraph runtime and exposes a clean API."""
from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Command
from sqlalchemy import select

from app.agent import make_compiled_graph
from app.agent.graph import open_checkpointer
from app.database import SessionLocal
from app.logging_config import get_logger
from app.models import (
    AgentAction,
    AgentActionStatus,
    ApprovalRequest,
    ApprovalStatus,
    ConversationSession,
    Message,
    MessageRole,
)

log = get_logger(__name__)


class GraphRuntime:
    """Holds the compiled graph and checkpointer for the app lifecycle."""

    def __init__(self) -> None:
        self._checkpointer_cm: AsyncIterator[AsyncPostgresSaver] | None = None
        self._checkpointer: AsyncPostgresSaver | None = None
        self._graph = None

    async def startup(self) -> None:
        log.info("graph runtime startup: opening checkpointer")
        self._checkpointer_cm = open_checkpointer()
        self._checkpointer = await self._checkpointer_cm.__aenter__()
        self._graph = make_compiled_graph(self._checkpointer)
        log.info("graph runtime ready")

    async def shutdown(self) -> None:
        log.info("graph runtime shutdown")
        if self._checkpointer_cm is not None:
            await self._checkpointer_cm.__aexit__(None, None, None)
        self._checkpointer_cm = None
        self._checkpointer = None
        self._graph = None

    @property
    def graph(self):
        if self._graph is None:
            raise RuntimeError("GraphRuntime is not started. Call startup() first.")
        return self._graph

    @property
    def checkpointer(self) -> AsyncPostgresSaver:
        if self._checkpointer is None:
            raise RuntimeError("GraphRuntime is not started. Call startup() first.")
        return self._checkpointer


runtime = GraphRuntime()


@asynccontextmanager
async def runtime_lifespan() -> AsyncIterator[None]:
    await runtime.startup()
    try:
        yield
    finally:
        await runtime.shutdown()


# ---- helpers used by API routes -------------------------------------------------


async def get_or_create_session(
    user_id: uuid.UUID,
    workspace_id: uuid.UUID,
    session_id: uuid.UUID | None,
    first_message: str,
) -> ConversationSession:
    """Return an existing session or create a new one for this conversation."""
    async with SessionLocal() as session:
        if session_id is not None:
            existing = await session.scalar(
                select(ConversationSession).where(
                    ConversationSession.id == session_id,
                    ConversationSession.user_id == user_id,
                    ConversationSession.workspace_id == workspace_id,
                )
            )
            if existing is not None:
                return existing

        thread_id = f"user-{user_id}-ws-{workspace_id}-{uuid.uuid4().hex[:12]}"
        new_session = ConversationSession(
            workspace_id=workspace_id,
            user_id=user_id,
            thread_id=thread_id,
            title=(first_message[:60] + "...") if len(first_message) > 60 else first_message,
        )
        session.add(new_session)
        await session.commit()
        await session.refresh(new_session)
        return new_session


async def save_user_message(session_id: uuid.UUID, content: str) -> Message:
    async with SessionLocal() as session:
        msg = Message(session_id=session_id, role=MessageRole.user, content=content)
        session.add(msg)
        await session.commit()
        await session.refresh(msg)
        return msg


async def save_assistant_message(
    session_id: uuid.UUID, content: str, meta: dict[str, Any] | None = None
) -> Message:
    async with SessionLocal() as session:
        msg = Message(
            session_id=session_id,
            role=MessageRole.assistant,
            content=content,
            meta=str(meta) if meta else None,
        )
        session.add(msg)
        await session.commit()
        await session.refresh(msg)
        return msg


async def create_approval_request(
    session_id: uuid.UUID,
    requester_id: uuid.UUID,
    plan: dict[str, Any],
    summary: str,
    description: str | None,
) -> ApprovalRequest:
    async with SessionLocal() as session:
        req = ApprovalRequest(
            session_id=session_id,
            requester_id=requester_id,
            action_type=plan.get("action_type", "unknown"),
            summary=summary,
            description=description,
            payload=plan.get("payload", {}) or {},
            status=ApprovalStatus.pending,
        )
        session.add(req)
        await session.commit()
        await session.refresh(req)
        return req


async def get_pending_approval(approval_id: uuid.UUID) -> ApprovalRequest | None:
    async with SessionLocal() as session:
        return await session.scalar(
            select(ApprovalRequest).where(ApprovalRequest.id == approval_id)
        )


async def log_agent_action(
    workspace_id: uuid.UUID,
    session_id: uuid.UUID | None,
    approval_request_id: uuid.UUID | None,
    plan: dict[str, Any],
    result: dict[str, Any],
    success: bool,
) -> None:
    async with SessionLocal() as session:
        action = AgentAction(
            workspace_id=workspace_id,
            session_id=session_id,
            approval_request_id=approval_request_id,
            action_type=plan.get("action_type", "unknown"),
            target_table=plan.get("target_table"),
            target_id=uuid.UUID(str(result["task_id"])) if isinstance(result, dict) and "task_id" in result else None,
            payload=plan.get("payload", {}) or {},
            result=result if isinstance(result, dict) else {"value": str(result)},
            status=(
                AgentActionStatus.executed
                if success
                else AgentActionStatus.failed
            ),
        )
        session.add(action)
        await session.commit()


def build_resume_command(decision: str) -> Command:
    return Command(resume=decision)


__all__ = [
    "GraphRuntime",
    "build_resume_command",
    "create_approval_request",
    "get_or_create_session",
    "get_pending_approval",
    "log_agent_action",
    "runtime",
    "runtime_lifespan",
    "save_assistant_message",
    "save_user_message",
]

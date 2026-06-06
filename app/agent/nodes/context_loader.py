"""Context loader node: load user/workspace context into state."""
from __future__ import annotations

import uuid
from typing import Any

from langchain_core.runnables import RunnableConfig
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agent.state import AgentState
from app.database import SessionLocal
from app.logging_config import get_logger, log_state_diff, timer
from app.models import Workspace, WorkspaceMember

log = get_logger(__name__)


async def context_loader(
    state: AgentState,
    config: RunnableConfig,
) -> dict[str, Any]:
    configurable = config.get("configurable", {}) or {}
    user_id_str: str = configurable.get("user_id", state.get("user_id") or "")
    workspace_id_str: str = configurable.get("workspace_id", state.get("workspace_id") or "")

    user_id = uuid.UUID(user_id_str) if user_id_str else None
    workspace_id = uuid.UUID(workspace_id_str) if workspace_id_str else None

    log.info(
        "node=context_loader",
        extra={"user_id": str(user_id) if user_id else None,
               "workspace_id": str(workspace_id) if workspace_id else None},
    )

    with timer(log, "db.context_loader", node="context_loader"):
        async with SessionLocal() as session:  # type: AsyncSession
            workspace = await session.scalar(
                select(Workspace).where(Workspace.id == workspace_id)
            ) if workspace_id else None
            member = await session.scalar(
                select(WorkspaceMember)
                .options(selectinload(WorkspaceMember.user))
                .where(
                    WorkspaceMember.workspace_id == workspace_id,
                    WorkspaceMember.user_id == user_id,
                )
            ) if workspace_id and user_id else None

    user_context: dict[str, Any] = {
        "user_id": str(user_id) if user_id else None,
        "workspace_id": str(workspace_id) if workspace_id else None,
        "workspace_name": workspace.name if workspace else None,
        "role": member.role if member else "guest",
    }
    log.info(
        "context loaded",
        extra={"workspace_name": user_context["workspace_name"], "role": user_context["role"]},
    )

    updates: dict[str, Any] = {
        "user_context": user_context,
    }
    if user_id is not None:
        updates["user_id"] = str(user_id)
    if workspace_id is not None:
        updates["workspace_id"] = str(workspace_id)

    log_state_diff(log, "context_loader", state, {**state, **updates})
    return updates

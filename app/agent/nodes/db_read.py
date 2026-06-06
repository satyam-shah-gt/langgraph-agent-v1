"""DB read node: simple, deterministic SQLAlchemy queries for the MVP.

It supports a small set of natural-language patterns and returns rows as dicts.
The action planner can do richer structured queries later.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.logging import log_node_io
from app.agent.state import AgentState
from app.database import SessionLocal
from app.logging_config import get_logger, timer
from app.models import Client, Task, TaskStatus

log = get_logger(__name__)


def _is_overdue_query(message: str) -> bool:
    text = message.lower()
    return "overdue" in text or ("due" in text and "past" in text)


def _list_clients(message: str) -> bool:
    text = message.lower()
    return ("list" in text or "show" in text or "all" in text) and "client" in text


def _list_tasks(message: str) -> bool:
    text = message.lower()
    return ("list" in text or "show" in text or "all" in text) and "task" in text


async def _fetch_overdue_tasks(session: AsyncSession, workspace_id: uuid.UUID) -> list[dict[str, Any]]:
    now = datetime.now(timezone.utc)
    stmt = (
        select(Task)
        .where(
            Task.workspace_id == workspace_id,
            Task.due_at.is_not(None),
            Task.due_at < now,
            Task.status.in_([TaskStatus.pending, TaskStatus.in_progress]),
        )
        .order_by(Task.due_at.asc())
        .limit(50)
    )
    result = await session.scalars(stmt)
    return [
        {
            "id": str(t.id),
            "title": t.title,
            "status": t.status.value,
            "priority": t.priority.value,
            "due_at": t.due_at.isoformat() if t.due_at else None,
            "client_id": str(t.client_id) if t.client_id else None,
        }
        for t in result
    ]


async def _fetch_clients(session: AsyncSession, workspace_id: uuid.UUID) -> list[dict[str, Any]]:
    stmt = select(Client).where(Client.workspace_id == workspace_id).order_by(Client.name).limit(50)
    result = await session.scalars(stmt)
    return [
        {
            "id": str(c.id),
            "name": c.name,
            "email": c.email,
            "company": c.company,
        }
        for c in result
    ]


async def _fetch_tasks(session: AsyncSession, workspace_id: uuid.UUID) -> list[dict[str, Any]]:
    stmt = (
        select(Task)
        .where(Task.workspace_id == workspace_id)
        .order_by(Task.due_at.asc().nulls_last(), Task.id.desc())
        .limit(50)
    )
    result = await session.scalars(stmt)
    return [
        {
            "id": str(t.id),
            "title": t.title,
            "status": t.status.value,
            "priority": t.priority.value,
            "client_id": str(t.client_id) if t.client_id else None,
            "due_at": t.due_at.isoformat() if t.due_at else None,
        }
        for t in result
    ]


async def db_read(state: AgentState, config) -> dict[str, Any]:
    workspace_id_str = state.get("workspace_id", "")
    workspace_id = uuid.UUID(workspace_id_str) if workspace_id_str else None
    message = state.get("user_message", "")

    log.info("node=db_read", extra={"workspace_id": str(workspace_id) if workspace_id else None, "user_message": message})

    if workspace_id is None:
        log.warning("db_read missing workspace_id")
        return {"db_results": [], "final_response": "I don't know which workspace to read from."}

    with timer(log, "db.db_read", workspace_id=str(workspace_id)):
        async with SessionLocal() as session:  # type: AsyncSession
            if _is_overdue_query(message):
                rows = await _fetch_overdue_tasks(session, workspace_id)
                kind = "overdue_tasks"
            elif _list_clients(message):
                rows = await _fetch_clients(session, workspace_id)
                kind = "clients"
            else:
                rows = await _fetch_tasks(session, workspace_id)
                kind = "tasks"

    count = len(rows)
    if count == 0:
        summary = "No matching records."
    else:
        summary = f"Found {count} record(s) ({kind})."
    log_node_io(log, "db_read", {"kind": kind, "rows": count})
    return {
        "db_results": rows,
        "final_response": summary,
    }

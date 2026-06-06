"""DB write node: execute approved actions against the database."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select

from app.agent.logging import log_node_io
from app.agent.state import AgentState
from app.database import SessionLocal
from app.logging_config import get_logger, timer
from app.models import AgentAction, AgentActionStatus, Task, TaskStatus

log = get_logger(__name__)


def _utcnow():
    return datetime.now(timezone.utc)


def _as_uuid(value: str | uuid.UUID | None) -> uuid.UUID | None:
    if value is None:
        return None
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


async def _create_task(session, workspace_id: uuid.UUID, payload: dict) -> dict[str, Any]:
    title = (payload.get("title") or "Untitled task").strip() or "Untitled task"
    client_id = _as_uuid(payload.get("client_id"))
    assignee_id = _as_uuid(payload.get("assignee_id"))
    task = Task(
        workspace_id=workspace_id,
        title=title,
        description=payload.get("description"),
        client_id=client_id,
        assignee_id=assignee_id,
        priority=payload.get("priority", "medium"),
        status=TaskStatus.pending,
        due_at=payload.get("due_at"),
    )
    session.add(task)
    await session.flush()
    return {
        "task_id": str(task.id),
        "title": task.title,
        "status": task.status.value,
    }


async def _update_task(session, workspace_id: uuid.UUID, payload: dict) -> dict[str, Any]:
    task_id_str = payload.get("task_id") or payload.get("id")
    if not task_id_str:
        return {"error": "task_id missing in payload"}
    task_id = _as_uuid(task_id_str)
    task = await session.scalar(
        select(Task).where(Task.id == task_id, Task.workspace_id == workspace_id)
    )
    if task is None:
        return {"error": f"task {task_id_str} not found"}

    for field in ("title", "description", "priority", "due_at"):
        if field in payload and payload[field] is not None:
            setattr(task, field, payload[field])

    for fk_field in ("client_id", "assignee_id"):
        if fk_field in payload and payload[fk_field] is not None:
            setattr(task, fk_field, _as_uuid(payload[fk_field]))

    if "status" in payload and payload["status"]:
        task.status = TaskStatus(payload["status"])
        if task.status == TaskStatus.completed:
            task.completed_at = _utcnow()

    await session.flush()
    return {
        "task_id": str(task.id),
        "title": task.title,
        "status": task.status.value,
    }


async def db_write(state: AgentState, config) -> dict[str, Any]:
    plan = state.get("planned_action") or {}
    workspace_id = _as_uuid(state.get("workspace_id"))
    session_id = _as_uuid(state.get("session_id"))
    action_type = plan.get("action_type")
    payload = plan.get("payload", {}) or {}

    log.info(
        "node=db_write",
        extra={"action_type": action_type, "workspace_id": str(workspace_id) if workspace_id else None},
    )

    if workspace_id is None:
        return {"final_response": "I could not write to the database without a workspace."}

    with timer(log, "db.db_write", action_type=action_type or "unknown"):
        async with SessionLocal() as session:
            if action_type == "create_task":
                result = await _create_task(session, workspace_id, payload)
            elif action_type == "update_task":
                result = await _update_task(session, workspace_id, payload)
            else:
                result = {"error": f"No DB write handler for action_type={action_type!r}"}

            success = "error" not in result
            action = AgentAction(
                workspace_id=workspace_id,
                session_id=session_id,
                action_type=action_type or "unknown",
                target_table=plan.get("target_table"),
                target_id=_as_uuid(result.get("task_id")) if "task_id" in result else None,
                payload=payload,
                result=result,
                status=(
                    AgentActionStatus.executed if success
                    else AgentActionStatus.failed
                ),
            )
            session.add(action)
            await session.commit()

    log_node_io(log, "db_write", {"action_type": action_type, "success": success, "result": result})
    return {
        "action_result": result,
        "final_response": (
            f"Action '{action_type}' executed."
            if success
            else f"Action failed: {result['error']}"
        ),
    }

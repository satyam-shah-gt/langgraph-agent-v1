"""Task CRUD endpoints - used to inspect data the agent operates on."""
from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import CurrentUserDep
from app.logging_config import get_logger
from app.models import Task
from app.schemas import TaskCreate, TaskOut, TaskUpdate

router = APIRouter(prefix="/tasks", tags=["tasks"])
log = get_logger(__name__)


@router.get("", response_model=list[TaskOut])
async def list_tasks(
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user=CurrentUserDep,
):
    rows = await session.scalars(
        select(Task)
        .where(Task.workspace_id == current_user.workspace_id)
        .order_by(Task.created_at.desc())
        .limit(100)
    )
    items = list(rows)
    log.info("list tasks", extra={"count": len(items), "workspace_id": str(current_user.workspace_id)})
    return items


@router.post("", response_model=TaskOut, status_code=201)
async def create_task(
    payload: TaskCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user=CurrentUserDep,
) -> Task:
    task = Task(
        workspace_id=current_user.workspace_id,
        **payload.model_dump(),
    )
    session.add(task)
    await session.commit()
    await session.refresh(task)
    log.info("task created", extra={"task_id": str(task.id), "title": task.title})
    return task


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: UUID,
    payload: TaskUpdate,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user=CurrentUserDep,
) -> Task:
    task = await session.scalar(
        select(Task).where(
            Task.id == task_id,
            Task.workspace_id == current_user.workspace_id,
        )
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(task, field, value)
    await session.commit()
    await session.refresh(task)
    log.info("task updated", extra={"task_id": str(task_id), "fields": list(payload.model_dump(exclude_unset=True).keys())})
    return task

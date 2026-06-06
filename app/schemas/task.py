from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, StringConstraints

from app.models.task import TaskPriority, TaskStatus
from app.schemas.common import TimestampedModel

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class TaskCreate(BaseModel):
    title: NonEmptyStr
    description: str | None = None
    client_id: UUID | None = None
    assignee_id: UUID | None = None
    priority: TaskPriority = TaskPriority.medium
    due_at: datetime | None = None


class TaskUpdate(BaseModel):
    title: NonEmptyStr | None = None
    description: str | None = None
    client_id: UUID | None = None
    assignee_id: UUID | None = None
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_at: datetime | None = None


class TaskOut(TimestampedModel):
    id: UUID
    workspace_id: UUID
    client_id: UUID | None
    assignee_id: UUID | None
    title: str
    description: str | None
    status: TaskStatus
    priority: TaskPriority
    due_at: datetime | None
    completed_at: datetime | None

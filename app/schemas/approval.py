from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.models.approval_request import ApprovalStatus


class ApprovalDecision(BaseModel):
    decision: Literal["approve", "reject"]
    note: str | None = None


class ApprovalOut(BaseModel):
    id: UUID
    session_id: UUID
    action_type: str
    summary: str
    description: str | None
    payload: dict
    status: ApprovalStatus
    decision_note: str | None
    decided_at: datetime | None
    created_at: datetime

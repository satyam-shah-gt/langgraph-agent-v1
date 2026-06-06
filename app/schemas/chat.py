from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.message import MessageRole


class ChatRequest(BaseModel):
    session_id: UUID | None = Field(
        default=None,
        description="Existing session id. Omit to start a new session.",
    )
    message: str = Field(min_length=1, max_length=8000)


class MessageOut(BaseModel):
    id: UUID
    role: MessageRole
    content: str
    created_at: datetime


class PendingApproval(BaseModel):
    id: UUID
    action_type: str
    summary: str
    description: str | None = None
    payload: dict


class ChatResponse(BaseModel):
    session_id: UUID
    thread_id: str
    run_id: str | None
    status: Literal["completed", "awaiting_approval", "error"]
    final_response: str | None = None
    pending_approval: PendingApproval | None = None
    error: str | None = None


class HistoryResponse(BaseModel):
    session_id: UUID
    messages: list[MessageOut]


class SessionStateResponse(BaseModel):
    session_id: UUID
    thread_id: str
    state: dict

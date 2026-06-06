"""Shared state for the AI Operations Agent graph."""
from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph.message import add_messages


Intent = Literal[
    "QUESTION",
    "DOCUMENT_SEARCH",
    "DOCUMENT_OPERATION",
    "DATABASE_QUERY",
    "CREATE_TASK",
    "UPDATE_TASK",
    "SEND_MESSAGE",
    "SCHEDULE_EVENT",
    "NEEDS_CLARIFICATION",
]

ApprovalDecision = Literal["approve", "reject"]


class PlannedAction(TypedDict, total=False):
    action_type: str
    target_table: str | None
    target_id: str | None  # UUID serialised as string
    payload: dict[str, Any]
    summary: str
    description: str | None
    approval_required: bool


class AgentState(TypedDict, total=False):
    # Identity / context (UUIDs serialised as strings)
    user_id: str
    workspace_id: str
    session_id: str
    thread_id: str
    user_message: str

    # Conversation memory
    conversation_history: Annotated[list[dict[str, Any]], add_messages]
    memory_updates: list[dict[str, Any]]
    memories: dict[str, str]

    # Routing
    detected_intent: Intent
    needs_clarification: bool
    clarification_question: str | None

    # Loaded data
    user_context: dict[str, Any]
    retrieved_documents: list[dict[str, Any]]
    db_results: list[dict[str, Any]]

    # Action handling
    planned_action: PlannedAction | None
    approval_request_id: str | None
    approval_required: bool
    approval_status: Literal["pending", "approved", "rejected", None]
    action_result: dict[str, Any] | None

    # Output
    final_response: str | None
    errors: list[str]


def to_uuid(value: uuid.UUID | str | None) -> str | None:
    return str(value) if value is not None else None

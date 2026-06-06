"""Conditional edge routing for the operations agent."""
from __future__ import annotations

from typing import Literal

from app.agent.state import AgentState

# Node name constants - keep in sync with `app/agent/graph.py`.
CONTEXT_LOADER = "context_loader"
MEMORY_READ = "memory_read"
INTENT_CLASSIFIER = "intent_classifier"
RAG_RETRIEVAL = "rag_retrieval"
DOCUMENT_ACTION = "document_action"
DB_READ = "db_read"
ACTION_PLANNER = "action_planner"
HUMAN_APPROVAL = "human_approval"
DB_WRITE = "db_write"
EXTERNAL_TOOL = "external_tool"
FINAL_RESPONSE = "final_response"
MEMORY_WRITE = "memory_write"

WriteRoute = Literal["db_write", "external_tool"]


def route_after_intent(state: AgentState) -> str:
    intent = state.get("detected_intent")
    if state.get("needs_clarification") or intent == "NEEDS_CLARIFICATION":
        return FINAL_RESPONSE
    if intent == "DOCUMENT_SEARCH":
        return RAG_RETRIEVAL
    if intent == "DOCUMENT_OPERATION":
        return DOCUMENT_ACTION
    if intent == "DATABASE_QUERY":
        return DB_READ
    if intent in {"CREATE_TASK", "UPDATE_TASK", "SEND_MESSAGE", "SCHEDULE_EVENT"}:
        return ACTION_PLANNER
    return FINAL_RESPONSE


def route_after_planner(state: AgentState) -> str:
    if state.get("needs_clarification"):
        return FINAL_RESPONSE
    plan = state.get("planned_action") or {}
    if not plan.get("approval_required"):
        action_type = plan.get("action_type")
        if action_type in {"send_message", "schedule_event"}:
            return EXTERNAL_TOOL
        return DB_WRITE
    return HUMAN_APPROVAL


def route_after_approval(state: AgentState) -> str:
    if state.get("approval_status") != "approved":
        return FINAL_RESPONSE
    plan = state.get("planned_action") or {}
    action_type = plan.get("action_type")
    if action_type in {"send_message", "schedule_event"}:
        return EXTERNAL_TOOL
    return DB_WRITE


__all__ = [
    "ACTION_PLANNER",
    "CONTEXT_LOADER",
    "DB_READ",
    "DB_WRITE",
    "DOCUMENT_ACTION",
    "EXTERNAL_TOOL",
    "FINAL_RESPONSE",
    "HUMAN_APPROVAL",
    "INTENT_CLASSIFIER",
    "MEMORY_READ",
    "MEMORY_WRITE",
    "RAG_RETRIEVAL",
    "WriteRoute",
    "route_after_approval",
    "route_after_intent",
    "route_after_planner",
]

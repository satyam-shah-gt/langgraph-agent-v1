"""Deterministic fake LLM used for local development and tests.

Activated when ``USE_MOCK_LLM=true``. It returns canned responses based on
simple keyword rules so the entire graph can be exercised without hitting
OpenAI.
"""
from __future__ import annotations

import json
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult


def _pick_intent(message: str) -> str:
    text = message.lower()
    if "overdue" in text or "show all tasks" in text or "list tasks" in text or "show tasks" in text:
        return "DATABASE_QUERY"
    if "client" in text and ("list" in text or "show" in text):
        return "DATABASE_QUERY"
    if "create" in text and "task" in text:
        return "CREATE_TASK"
    if "update" in text and "task" in text:
        return "UPDATE_TASK"
    if "send" in text or "email" in text or "message" in text:
        return "SEND_MESSAGE"
    if "schedule" in text or "meeting" in text or "calendar" in text:
        return "SCHEDULE_EVENT"
    if "document" in text or "policy" in text or "handbook" in text:
        return "DOCUMENT_SEARCH"
    if "?" in text:
        return "QUESTION"
    return "NEEDS_CLARIFICATION"


def _plan(message: str) -> dict[str, Any]:
    text = message.lower()
    if "create" in text and "task" in text:
        title = "Follow up with client"
        for kw in ("called", "about ", "for "):
            if kw in text:
                title = text[text.find(kw):].strip().split(".")[0].strip() or title
                break
        return {
            "action_type": "create_task",
            "target_table": "tasks",
            "target_id": None,
            "payload": {"title": title, "priority": "medium"},
            "summary": f"Create task: {title}",
            "description": f"I will create a new task titled '{title}'.",
            "approval_required": True,
        }
    if "update" in text and "task" in text:
        return {
            "action_type": "update_task",
            "target_table": "tasks",
            "target_id": 1,
            "payload": {"status": "completed"},
            "summary": "Mark task #1 as completed",
            "description": "I will update the status of task #1 to completed.",
            "approval_required": True,
        }
    return {
        "action_type": "needs_clarification",
        "target_table": None,
        "target_id": None,
        "payload": {},
        "summary": "I need more details",
        "description": "Could you clarify what action you would like me to take?",
        "approval_required": False,
    }


def _final(message: str, intent: str) -> str:
    text = message.lower()
    if intent == "DATABASE_QUERY":
        if "overdue" in text:
            return "I checked the database and found 1 overdue task. Task 1: 'Send invoice to Acme' is past its due date."
        if "client" in text:
            return "I found 2 clients in the workspace: Acme Corp and Globex."
        return "I retrieved the task list. The workspace has 2 tasks currently."
    if intent == "CREATE_TASK":
        return "I drafted a new task. Please approve so I can save it."
    if intent == "UPDATE_TASK":
        return "I prepared an update for the task. Please approve so I can apply it."
    if intent == "DOCUMENT_SEARCH":
        return "I would search documents, but RAG is not enabled in the MVP."
    if intent == "NEEDS_CLARIFICATION":
        return "Could you tell me a bit more about what you want to do?"
    return "Done. Let me know if you need anything else."


def _compose(messages: list[BaseMessage]) -> str:
    user_text = ""
    system_text = ""
    for m in messages:
        content = getattr(m, "content", "") or ""
        tname = type(m).__name__
        if tname == "SystemMessage":
            system_text += content + "\n"
        else:
            user_text += content + "\n"
    user_text = user_text.strip()
    sys_lower = system_text.lower()
    if "intent classifier" in sys_lower:
        return _pick_intent(user_text)
    if "structured action plan" in sys_lower or "action plan" in sys_lower:
        return json.dumps(_plan(user_text))
    if "operations assistant" in sys_lower:
        intent = _pick_intent(user_text)
        return _final(user_text, intent)
    return "OK"


class MockChatModel(BaseChatModel):
    """Fake chat model that returns canned responses for the operations agent."""

    @property
    def _llm_type(self) -> str:
        return "mock"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager=None,
        **kwargs: Any,
    ) -> ChatResult:
        text = _compose(messages)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager=None,
        **kwargs: Any,
    ):
        text = _compose(messages)
        for token in text.split(" "):
            yield ChatGenerationChunk(message=AIMessageChunk(content=token + " "))

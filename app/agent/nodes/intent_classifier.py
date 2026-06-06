"""Intent classifier node: pick one intent for the user message."""
from __future__ import annotations

from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from app.agent.llm import get_llm
from app.agent.logging import log_node_io
from app.agent.prompts import INTENT_CLASSIFIER_PROMPT
from app.agent.state import AgentState, Intent
from app.logging_config import get_logger

log = get_logger(__name__)

_VALID_INTENTS: set[Intent] = {
    "QUESTION",
    "DOCUMENT_SEARCH",
    "DOCUMENT_OPERATION",
    "DATABASE_QUERY",
    "CREATE_TASK",
    "UPDATE_TASK",
    "SEND_MESSAGE",
    "SCHEDULE_EVENT",
    "NEEDS_CLARIFICATION",
}


async def intent_classifier(
    state: AgentState,
    config: RunnableConfig,
) -> dict[str, Any]:
    message = state.get("user_message", "")
    log.info("node=intent_classifier", extra={"user_message": message})

    llm = get_llm()
    response = await llm.ainvoke(
        [
            SystemMessage(content=INTENT_CLASSIFIER_PROMPT.format(message=message)),
            HumanMessage(content=message),
        ],
        config=config,
    )
    raw = (response.content or "").strip().upper().split()[0] if response.content else ""
    raw = raw.strip("`.,:;\"'")
    intent: Intent = raw if raw in _VALID_INTENTS else "NEEDS_CLARIFICATION"

    log_node_io(log, "intent_classifier", {"raw": raw, "picked": intent})

    return {
        "detected_intent": intent,
        "needs_clarification": intent == "NEEDS_CLARIFICATION",
    }

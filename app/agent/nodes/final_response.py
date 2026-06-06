"""Final response node: synthesize a clean user-facing message."""
from __future__ import annotations

from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from app.agent.llm import get_llm
from app.agent.logging import log_node_io
from app.agent.prompts import FINAL_RESPONSE_PROMPT
from app.agent.state import AgentState
from app.logging_config import get_logger

log = get_logger(__name__)


async def final_response(
    state: AgentState,
    config: RunnableConfig,
) -> dict[str, Any]:
    llm = get_llm()
    user_message = state.get("user_message", "")

    log.info("node=final_response", extra={"intent": state.get("detected_intent")})

    response = await llm.ainvoke(
        [
            SystemMessage(
                content=FINAL_RESPONSE_PROMPT.format(
                    user_message=user_message,
                    intent=state.get("detected_intent", "QUESTION"),
                    db_results=state.get("db_results", []),
                    planned_action=state.get("planned_action"),
                    action_result=state.get("action_result"),
                    errors=state.get("errors", []),
                    existing_response=state.get("final_response", ""),
                    memories=state.get("memories", {}) or {},
                )
            ),
            HumanMessage(content=user_message),
        ],
        config=config,
    )
    text = (response.content or "").strip()
    if not text:
        text = "I processed your request. Let me know if you need anything else."
    log_node_io(log, "final_response", {"length": len(text)})
    return {"final_response": text}

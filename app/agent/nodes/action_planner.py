"""Action planner node: turn an intent + user message into a structured plan."""
from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from app.agent.llm import get_llm
from app.agent.logging import log_node_io
from app.agent.prompts import ACTION_PLANNER_PROMPT
from app.agent.state import AgentState, PlannedAction
from app.logging_config import get_logger

log = get_logger(__name__)

_RISKY_ACTIONS = {"create_task", "update_task", "send_message", "schedule_event"}


def _coerce_plan(raw: str) -> PlannedAction:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {
            "action_type": "needs_clarification",
            "target_table": None,
            "target_id": None,
            "payload": {},
            "summary": "Unable to plan action",
            "description": "The planner could not produce a valid action plan.",
            "approval_required": False,
        }
    action_type = str(data.get("action_type", "needs_clarification"))
    target_id = data.get("target_id")
    if target_id is not None:
        target_id = str(target_id)
    return {
        "action_type": action_type,
        "target_table": data.get("target_table"),
        "target_id": target_id,
        "payload": data.get("payload") or {},
        "summary": data.get("summary", ""),
        "description": data.get("description"),
        "approval_required": action_type in _RISKY_ACTIONS,
    }


async def action_planner(
    state: AgentState,
    config: RunnableConfig,
) -> dict[str, Any]:
    llm = get_llm()
    intent = state.get("detected_intent", "QUESTION")
    message = state.get("user_message", "")
    context = state.get("user_context", {})

    log.info("node=action_planner", extra={"intent": intent, "user_message": message})

    response = await llm.ainvoke(
        [
            SystemMessage(
                content=ACTION_PLANNER_PROMPT.format(
                    intent=intent,
                    message=message,
                    context=json.dumps(context, default=str),
                )
            ),
            HumanMessage(content=message),
        ],
        config=config,
    )
    raw_response = response.content or ""
    log.debug("planner raw", extra={"raw": raw_response})
    plan = _coerce_plan(raw_response)

    needs_clarification = plan["action_type"] == "needs_clarification"
    log_node_io(
        log,
        "action_planner",
        {
            "action_type": plan["action_type"],
            "approval_required": plan.get("approval_required", False),
            "needs_clarification": needs_clarification,
        },
    )
    return {
        "planned_action": plan,
        "approval_required": plan.get("approval_required", False),
        "needs_clarification": needs_clarification,
        "clarification_question": plan.get("description") if needs_clarification else None,
    }

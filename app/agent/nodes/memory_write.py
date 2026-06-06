"""Memory write: ask the LLM to extract memorable facts/preferences/rules from
the conversation and upsert them on the user."""
from __future__ import annotations

import json
import uuid
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.agent.llm import get_llm
from app.agent.logging import log_node_io
from app.agent.state import AgentState
from app.logging_config import get_logger
from app.services.memory import upsert_many

log = get_logger(__name__)

EXTRACT_PROMPT = """You are updating a user's long-term memory based on the current
conversation. The user has these existing memories:

{existing}

You may ADD or UPDATE entries. Rules:
- Only persist things the user expressed as a clear preference, rule, or stable fact.
- Do NOT store transient task data, system metadata, or speculative inferences.
- Each entry: {{ "key": "snake_case", "value": "string", "category": "preference|pattern|rule|fact", "confidence": 0.0-1.0 }}
- If there is nothing new to remember, return an empty array: []

Return ONLY valid JSON: a list of memory objects.

Conversation:
{conversation}
"""


def _format_conversation(state: AgentState) -> str:
    lines: list[str] = []
    history = state.get("conversation_history") or []
    for m in history:
        if isinstance(m, dict):
            role = m.get("role") or m.get("type") or "human"
            content = m.get("content", "")
        else:
            role = getattr(m, "type", "human")
            content = getattr(m, "content", "")
        lines.append(f"[{role}] {content}")
    lines.append(f"[user] {state.get('user_message', '')}")
    lines.append(f"[assistant] {state.get('final_response', '')}")
    return "\n".join(lines)


async def memory_write(state: AgentState, config) -> dict[str, Any]:
    user_id_str = state.get("user_id", "")
    if not user_id_str:
        return {}
    user_id = uuid.UUID(user_id_str)

    existing = state.get("memories", {}) or {}
    existing_block = (
        "\n".join(f"- {k}: {v}" for k, v in existing.items())
        if existing
        else "(no existing memories)"
    )
    conversation = _format_conversation(state)

    llm = get_llm()
    try:
        response = await llm.ainvoke(
            [
                SystemMessage(
                    content=EXTRACT_PROMPT.format(
                        existing=existing_block,
                        conversation=conversation,
                    )
                ),
                HumanMessage(content="Extract memories as JSON."),
            ],
            config=config,
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("memory_write LLM failed", extra={"err": str(exc)})
        return {}

    raw = (response.content or "").strip()
    if not raw:
        return {}
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        log.warning("memory_write parse failed", extra={"raw": raw[:200]})
        return {}
    if not isinstance(parsed, list):
        return {}

    session_id_str = state.get("session_id")
    source_session_id: uuid.UUID | None = None
    if session_id_str:
        try:
            source_session_id = uuid.UUID(session_id_str)
        except (TypeError, ValueError):
            log.warning("memory_write bad session_id", extra={"session_id": session_id_str})

    saved = await upsert_many(
        user_id=user_id,
        memories=parsed,
        source_session_id=source_session_id,
    )
    log_node_io(log, "memory_write", {"extracted": len(parsed), "saved": len(saved)})
    return {
        "memories": {**existing, **{m.key: m.value for m in saved}},
    }

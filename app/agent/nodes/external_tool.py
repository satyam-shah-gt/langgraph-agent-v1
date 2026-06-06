"""External tool node (stub for MVP)."""
from __future__ import annotations

import uuid
from typing import Any

from app.agent.logging import log_node_io
from app.agent.state import AgentState
from app.database import SessionLocal
from app.logging_config import get_logger
from app.models import AgentAction, AgentActionStatus

log = get_logger(__name__)


async def external_tool(state: AgentState, config) -> dict[str, Any]:
    plan = state.get("planned_action") or {}
    action_type = plan.get("action_type")
    workspace_id = state.get("workspace_id")
    session_id = state.get("session_id")

    result = {
        "error": "External tool integration is not enabled in the MVP.",
        "planned_action_type": action_type,
    }
    log_node_io(log, "external_tool", {"action_type": action_type, "stub": True})

    if workspace_id and session_id:
        try:
            async with SessionLocal() as session:
                action = AgentAction(
                    workspace_id=uuid.UUID(workspace_id),
                    session_id=uuid.UUID(session_id),
                    action_type=action_type or "unknown",
                    target_table=plan.get("target_table"),
                    payload=plan.get("payload", {}),
                    result=result,
                    status=AgentActionStatus.failed,
                )
                session.add(action)
                await session.commit()
        except Exception as exc:  # noqa: BLE001
            log.warning("external_tool audit log failed", extra={"err": str(exc)})

    return {
        "action_result": result,
        "final_response": (
            "I would call an external tool here, but tool integrations are not wired up yet."
        ),
    }

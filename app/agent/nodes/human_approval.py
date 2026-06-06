"""Human approval node using LangGraph `interrupt`.

The graph pauses here, persists the checkpoint, and resumes when the user
sends back a `Command(resume=...)` with the decision.
"""
from __future__ import annotations

import uuid
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt
from sqlalchemy import select

from app.agent.state import AgentState
from app.database import SessionLocal
from app.logging_config import get_logger
from app.models import ApprovalRequest, ApprovalStatus

log = get_logger(__name__)


async def human_approval(
    state: AgentState,
    config: RunnableConfig,
) -> dict[str, Any]:
    plan = state.get("planned_action") or {}
    summary = plan.get("summary", "Action requires approval")
    description = plan.get("description")

    log.info(
        "interrupt firing",
        extra={
            "node": "human_approval",
            "action_type": plan.get("action_type"),
            "summary": summary,
        },
    )

    decision = interrupt(
        {
            "action_type": plan.get("action_type"),
            "summary": summary,
            "description": description,
            "payload": plan.get("payload", {}),
        }
    )

    decision_value = (decision or "").lower() if isinstance(decision, str) else ""
    approved = decision_value == "approve"

    configurable = (config or {}).get("configurable", {}) or {}
    request_id_str = configurable.get("approval_request_id") or state.get("approval_request_id")
    request_id = uuid.UUID(request_id_str) if request_id_str else None

    if request_id is not None:
        async with SessionLocal() as session:
            req = await session.scalar(
                select(ApprovalRequest).where(ApprovalRequest.id == request_id)
            )
            if req is not None and req.status == ApprovalStatus.pending:
                req.status = (
                    ApprovalStatus.approved if approved else ApprovalStatus.rejected
                )
                req.decision_note = (
                    "Rejected by user." if not approved else None
                )
                await session.commit()

    log.info(
        "approval decided",
        extra={
            "node": "human_approval",
            "decision": "approved" if approved else "rejected",
            "approval_request_id": str(request_id) if request_id else None,
        },
    )

    return {
        "approval_status": "approved" if approved else "rejected",
    }

"""Approval routes: approve or reject a pending action and resume the graph."""
from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import CurrentUserDep
from app.logging_config import get_logger, timer
from app.models import ApprovalRequest, ApprovalStatus, ConversationSession
from app.schemas import ApprovalDecision, ApprovalOut
from app.services import build_resume_command, runtime, save_assistant_message

router = APIRouter(prefix="/approvals", tags=["approvals"])
log = get_logger(__name__)


@router.post("/{approval_id}/decide", response_model=ApprovalOut)
async def decide(
    approval_id: UUID,
    payload: ApprovalDecision,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user=CurrentUserDep,
) -> ApprovalOut:
    log.info("approval decide", extra={"approval_id": str(approval_id), "decision": payload.decision})
    req = await session.scalar(
        select(ApprovalRequest).where(ApprovalRequest.id == approval_id)
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Approval request not found")
    if req.status != ApprovalStatus.pending:
        raise HTTPException(status_code=409, detail=f"Approval already {req.status.value}")

    conv = await session.scalar(
        select(ConversationSession).where(ConversationSession.id == req.session_id)
    )
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation session not found")

    config: dict[str, Any] = {
        "configurable": {
            "thread_id": conv.thread_id,
            "user_id": str(current_user.id),
            "workspace_id": str(current_user.workspace_id),
            "session_id": str(conv.id),
            "approval_request_id": str(approval_id),
        }
    }

    try:
        with timer(log, "graph.resume", approval_id=str(approval_id), decision=payload.decision):
            await runtime.graph.ainvoke(
                build_resume_command(payload.decision),
                config=config,
            )
    except Exception as exc:  # noqa: BLE001
        log.exception("resume failed", extra={"approval_id": str(approval_id)})
        raise HTTPException(status_code=500, detail=f"Resume failed: {exc}") from exc

    await session.refresh(req)
    state = await runtime.graph.aget_state(config)
    final_response = (state.values or {}).get("final_response")
    if final_response:
        await save_assistant_message(conv.id, final_response)

    log.info(
        "approval processed",
        extra={"approval_id": str(approval_id), "status": req.status.value},
    )
    return ApprovalOut(
        id=req.id,
        session_id=req.session_id,
        action_type=req.action_type,
        summary=req.summary,
        description=req.description,
        payload=req.payload,
        status=req.status,
        decision_note=req.decision_note,
        decided_at=req.decided_at,
        created_at=req.created_at,
    )

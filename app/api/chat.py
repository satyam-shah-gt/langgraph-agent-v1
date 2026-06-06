"""Chat endpoint: send a message to the agent and stream the response."""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from langchain_core.runnables import RunnableConfig

from app.deps import CurrentUserDep
from app.logging_config import get_logger, timer
from app.schemas import ChatRequest, ChatResponse, PendingApproval
from app.services import (
    create_approval_request,
    get_or_create_session,
    runtime,
    save_assistant_message,
    save_user_message,
)

router = APIRouter(prefix="/chat", tags=["chat"])
log = get_logger(__name__)


@router.post("", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    current_user=CurrentUserDep,
) -> ChatResponse:
    log.info(
        "chat request",
        extra={
            "user_id": str(current_user.id),
            "session_id": str(payload.session_id) if payload.session_id else None,
            "user_message": payload.message,
        },
    )
    session = await get_or_create_session(
        user_id=current_user.id,
        workspace_id=current_user.workspace_id,
        session_id=payload.session_id,
        first_message=payload.message,
    )
    log.info(
        "session resolved",
        extra={"session_id": str(session.id), "thread_id": session.thread_id},
    )
    await save_user_message(session.id, payload.message)

    config: RunnableConfig = {
        "configurable": {
            "thread_id": session.thread_id,
            "user_id": str(current_user.id),
            "workspace_id": str(current_user.workspace_id),
            "session_id": str(session.id),
        }
    }

    initial_state: dict[str, Any] = {
        "user_id": str(current_user.id),
        "workspace_id": str(current_user.workspace_id),
        "session_id": str(session.id),
        "thread_id": session.thread_id,
        "user_message": payload.message,
    }

    approval_request_id: uuid.UUID | None = None
    pending_approval_payload: dict[str, Any] | None = None

    try:
        with timer(log, "graph.stream", session_id=str(session.id)):
            async for event in runtime.graph.astream(initial_state, config=config, stream_mode="values"):
                if not isinstance(event, dict):
                    continue
                plan = event.get("planned_action")
                if (
                    plan
                    and plan.get("approval_required")
                    and event.get("approval_status") is None
                    and approval_request_id is None
                ):
                    log.info("interrupt detected, creating approval", extra={"plan_summary": plan.get("summary")})
                    req = await create_approval_request(
                        session_id=session.id,
                        requester_id=current_user.id,
                        plan=plan,
                        summary=plan.get("summary", "Action requires approval"),
                        description=plan.get("description"),
                    )
                    approval_request_id = req.id
                    pending_approval_payload = {
                        "id": str(req.id),
                        "action_type": req.action_type,
                        "summary": req.summary,
                        "description": req.description,
                        "payload": req.payload,
                    }
                    break
    except Exception as exc:  # noqa: BLE001
        log.exception("agent run failed", extra={"session_id": str(session.id)})
        raise HTTPException(status_code=500, detail=f"Agent run failed: {exc}") from exc

    if pending_approval_payload is not None:
        message = (
            "I need your approval before I can proceed. "
            f"Action: {pending_approval_payload['summary']}"
        )
        await save_assistant_message(
            session.id,
            message,
            meta={"pending_approval_id": str(approval_request_id)},
        )
        log.info(
            "chat awaiting_approval",
            extra={"session_id": str(session.id), "approval_id": str(approval_request_id)},
        )
        return ChatResponse(
            session_id=session.id,
            thread_id=session.thread_id,
            run_id=None,
            status="awaiting_approval",
            final_response=message,
            pending_approval=PendingApproval(**pending_approval_payload),
        )

    state = await runtime.graph.aget_state(config)
    final = (state.values or {}).get("final_response") or "Done."
    await save_assistant_message(session.id, final)
    log.info("chat completed", extra={"session_id": str(session.id), "length": len(final)})
    return ChatResponse(
        session_id=session.id,
        thread_id=session.thread_id,
        run_id=None,
        status="completed",
        final_response=final,
    )

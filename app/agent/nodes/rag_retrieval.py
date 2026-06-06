"""RAG retrieval node (stub for MVP)."""
from __future__ import annotations

from typing import Any

from app.agent.logging import log_node_io
from app.agent.state import AgentState
from app.logging_config import get_logger

log = get_logger(__name__)


async def rag_retrieval(state: AgentState, config) -> dict[str, Any]:
    msg = (
        "I would normally search the document store, but RAG is not enabled in the MVP. "
        "Please add a vector store to enable this node."
    )
    log_node_io(log, "rag_retrieval", {"docs": 0, "stub": True})
    return {
        "retrieved_documents": [
            {
                "id": "00000000-0000-0000-0000-000000000000",
                "title": "RAG not enabled",
                "snippet": "Vector store is not wired up in the MVP. This is a stub response.",
            }
        ],
        "final_response": msg,
    }

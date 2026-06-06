"""Memory read: load long-term memories and inject into agent state."""
from __future__ import annotations

import uuid
from typing import Any

from app.agent.logging import log_node_io
from app.agent.state import AgentState
from app.logging_config import get_logger
from app.services.memory import get_memories_dict

log = get_logger(__name__)


async def memory_read(state: AgentState, config) -> dict[str, Any]:
    user_id_str = state.get("user_id", "")
    if not user_id_str:
        return {"memories": {}}
    user_id = uuid.UUID(user_id_str)
    mems = await get_memories_dict(user_id)
    log_node_io(log, "memory_read", {"count": len(mems), "user_id": str(user_id)})
    return {"memories": mems}

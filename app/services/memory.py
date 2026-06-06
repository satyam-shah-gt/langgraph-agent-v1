"""Long-term memory service: store/retrieve user preferences and patterns.

Memory is stored as key/value rows on `user_memories`. Each row has a
`category` (preference, pattern, rule, fact), a confidence score, and an
optional `source_session_id` to track provenance.

The agent's flow reads memory at the start (memory_read) and writes new
entries after the final response (memory_write). The LLM decides which
memories to save.
"""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.database import SessionLocal
from app.logging_config import get_logger, timer
from app.models import UserMemory

log = get_logger(__name__)

VALID_CATEGORIES = {"preference", "pattern", "rule", "fact"}


async def list_memories(user_id: uuid.UUID) -> list[dict[str, Any]]:
    async with SessionLocal() as session:
        rows = await session.scalars(
            select(UserMemory)
            .where(UserMemory.user_id == user_id)
            .order_by(UserMemory.updated_at.desc())
        )
        return [
            {
                "id": str(m.id),
                "key": m.key,
                "value": m.value,
                "category": m.category,
                "confidence": m.confidence,
            }
            for m in rows
        ]


async def get_memories_dict(user_id: uuid.UUID) -> dict[str, str]:
    """Return a flat key->value dict, used to inject into the agent state."""
    async with SessionLocal() as session:
        rows = await session.scalars(
            select(UserMemory).where(UserMemory.user_id == user_id)
        )
        return {m.key: m.value for m in rows}


async def upsert_memory(
    user_id: uuid.UUID,
    key: str,
    value: str,
    category: str = "preference",
    confidence: float = 1.0,
    source_session_id: uuid.UUID | None = None,
) -> UserMemory:
    if category not in VALID_CATEGORIES:
        category = "preference"
    async with SessionLocal() as session:
        stmt = (
            pg_insert(UserMemory)
            .values(
                user_id=user_id,
                key=key,
                value=value,
                category=category,
                confidence=confidence,
                source_session_id=source_session_id,
            )
            .on_conflict_do_update(
                index_elements=["user_id", "key"],
                set_={
                    "value": value,
                    "category": category,
                    "confidence": confidence,
                    "updated_at": UserMemory.__table__.c.updated_at,
                },
            )
            .returning(UserMemory)
        )
        result = await session.execute(stmt)
        await session.commit()
        return result.scalar_one()


async def upsert_many(
    user_id: uuid.UUID,
    memories: list[dict[str, Any]],
    source_session_id: uuid.UUID | None = None,
) -> list[UserMemory]:
    saved: list[UserMemory] = []
    for mem in memories:
        key = (mem.get("key") or "").strip()
        value = (mem.get("value") or "").strip()
        if not key or not value:
            continue
        category = mem.get("category", "preference")
        confidence = float(mem.get("confidence", 1.0))
        with timer(log, "memory.upsert", key=key[:60], category=category):
            row = await upsert_memory(
                user_id=user_id,
                key=key,
                value=value,
                category=category,
                confidence=confidence,
                source_session_id=source_session_id,
            )
            saved.append(row)
    return saved


async def delete_memory(user_id: uuid.UUID, key: str) -> bool:
    async with SessionLocal() as session:
        mem = await session.scalar(
            select(UserMemory).where(
                UserMemory.user_id == user_id, UserMemory.key == key
            )
        )
        if mem is None:
            return False
        await session.delete(mem)
        await session.commit()
        return True


__all__ = [
    "delete_memory",
    "get_memories_dict",
    "list_memories",
    "upsert_memory",
    "upsert_many",
]

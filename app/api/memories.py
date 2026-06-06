"""Long-term memory endpoints: inspect, create, update, delete."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.database import SessionLocal
from app.deps import CurrentUserDep
from app.logging_config import get_logger
from app.models import UserMemory
from app.schemas.memory import MemoryCreate, MemoryOut, MemoryUpdate
from app.services import memory as memory_service

router = APIRouter(prefix="/memories", tags=["memories"])
log = get_logger(__name__)


async def _row_to_out(row: UserMemory) -> MemoryOut:
    return MemoryOut(
        id=str(row.id),
        key=row.key,
        value=row.value,
        category=row.category,
        confidence=row.confidence,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.get("", response_model=list[MemoryOut])
async def list_memories(current_user=CurrentUserDep):
    async with SessionLocal() as session:
        rows = await session.scalars(
            select(UserMemory)
            .where(UserMemory.user_id == current_user.id)
            .order_by(UserMemory.updated_at.desc())
            .limit(500)
        )
        return [await _row_to_out(r) for r in rows]


@router.post("", response_model=MemoryOut, status_code=201)
async def create_or_update_memory(
    payload: MemoryCreate,
    current_user=CurrentUserDep,
):
    row = await memory_service.upsert_memory(
        user_id=current_user.id,
        key=payload.key,
        value=payload.value,
        category=payload.category,
        confidence=payload.confidence,
    )
    log.info("memory upserted", extra={"key": row.key, "user_id": str(current_user.id)})
    return await _row_to_out(row)


@router.patch("/{key}", response_model=MemoryOut)
async def update_memory(
    key: str,
    payload: MemoryUpdate,
    current_user=CurrentUserDep,
):
    updates = payload.model_dump(exclude_unset=True)
    if "value" in updates:
        row = await memory_service.upsert_memory(
            user_id=current_user.id,
            key=key,
            value=updates["value"],
            category=updates.get("category", "preference"),
            confidence=updates.get("confidence", 1.0),
        )
    else:
        async with SessionLocal() as session:
            row = await session.scalar(
                select(UserMemory).where(
                    UserMemory.user_id == current_user.id,
                    UserMemory.key == key,
                )
            )
            if row is None:
                raise HTTPException(status_code=404, detail="Memory not found")
            if "category" in updates:
                row.category = updates["category"]
            if "confidence" in updates:
                row.confidence = updates["confidence"]
            await session.commit()
            await session.refresh(row)
    return await _row_to_out(row)


@router.delete("/{key}", status_code=204)
async def delete_memory(
    key: str,
    current_user=CurrentUserDep,
):
    ok = await memory_service.delete_memory(current_user.id, key)
    if not ok:
        raise HTTPException(status_code=404, detail="Memory not found")
    log.info("memory deleted", extra={"key": key, "user_id": str(current_user.id)})
    return None

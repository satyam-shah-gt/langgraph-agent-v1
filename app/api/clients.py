"""Client CRUD endpoints - used to inspect data the agent operates on."""
from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import CurrentUserDep
from app.logging_config import get_logger
from app.models import Client
from app.schemas import ClientCreate, ClientOut, ClientUpdate

router = APIRouter(prefix="/clients", tags=["clients"])
log = get_logger(__name__)


@router.get("", response_model=list[ClientOut])
async def list_clients(
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user=CurrentUserDep,
):
    rows = await session.scalars(
        select(Client)
        .where(Client.workspace_id == current_user.workspace_id)
        .order_by(Client.name)
        .limit(200)
    )
    items = list(rows)
    log.info("list clients", extra={"count": len(items), "workspace_id": str(current_user.workspace_id)})
    return items


@router.post("", response_model=ClientOut, status_code=201)
async def create_client(
    payload: ClientCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user=CurrentUserDep,
) -> Client:
    client = Client(
        workspace_id=current_user.workspace_id,
        **payload.model_dump(),
    )
    session.add(client)
    await session.commit()
    await session.refresh(client)
    log.info("client created", extra={"client_id": str(client.id), "name": client.name})
    return client


@router.patch("/{client_id}", response_model=ClientOut)
async def update_client(
    client_id: UUID,
    payload: ClientUpdate,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user=CurrentUserDep,
) -> Client:
    client = await session.scalar(
        select(Client).where(
            Client.id == client_id,
            Client.workspace_id == current_user.workspace_id,
        )
    )
    if client is None:
        raise HTTPException(status_code=404, detail="Client not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(client, field, value)
    await session.commit()
    await session.refresh(client)
    log.info("client updated", extra={"client_id": str(client_id), "fields": list(payload.model_dump(exclude_unset=True).keys())})
    return client

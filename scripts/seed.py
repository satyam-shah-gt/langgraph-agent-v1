"""Seed minimal data so the agent has something to query and act on."""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.database import SessionLocal
from app.logging_config import configure_logging
from app.models import Client, Task, TaskPriority, TaskStatus, User, Workspace, WorkspaceMember

USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
WORKSPACE_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")


async def main() -> None:
    configure_logging()
    async with SessionLocal() as session:
        workspace = await session.scalar(select(Workspace).where(Workspace.id == WORKSPACE_ID))
        if workspace is None:
            workspace = Workspace(id=WORKSPACE_ID, name="Default Workspace", slug="default")
            session.add(workspace)
            await session.flush()

        user = await session.scalar(select(User).where(User.id == USER_ID))
        if user is None:
            user = User(id=USER_ID, email="dev@local", full_name="Dev User", is_active=True)
            session.add(user)
            await session.flush()

        member = await session.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace.id,
                WorkspaceMember.user_id == user.id,
            )
        )
        if member is None:
            member = WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner")
            session.add(member)

        existing_clients = (await session.scalars(select(Client))).all()
        if not existing_clients:
            session.add_all(
                [
                    Client(
                        workspace_id=workspace.id,
                        name="Acme Corp",
                        email="hello@acme.test",
                        company="Acme",
                    ),
                    Client(
                        workspace_id=workspace.id,
                        name="Globex",
                        email="contact@globex.test",
                        company="Globex",
                    ),
                ]
            )

        existing_tasks = (await session.scalars(select(Task))).all()
        if not existing_tasks:
            now = datetime.now(timezone.utc)
            session.add_all(
                [
                    Task(
                        workspace_id=workspace.id,
                        title="Send invoice to Acme",
                        status=TaskStatus.pending,
                        priority=TaskPriority.high,
                        due_at=now - timedelta(days=1),
                    ),
                    Task(
                        workspace_id=workspace.id,
                        title="Schedule Q2 review with Globex",
                        status=TaskStatus.in_progress,
                        priority=TaskPriority.medium,
                        due_at=now + timedelta(days=3),
                    ),
                ]
            )

        await session.commit()
        print("Seed complete.")
        print(f"  workspace id = {workspace.id}")
        print(f"  user id      = {user.id}")


if __name__ == "__main__":
    asyncio.run(main())

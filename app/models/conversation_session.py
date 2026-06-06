import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, uuid_pk

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.workspace import Workspace
    from app.models.message import Message
    from app.models.approval_request import ApprovalRequest
    from app.models.agent_action import AgentAction


class ConversationSession(Base, TimestampMixin):
    __tablename__ = "conversation_sessions"

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    thread_id: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)

    workspace: Mapped["Workspace"] = relationship(back_populates="sessions")
    user: Mapped["User"] = relationship(back_populates="sessions")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="Message.created_at",
    )
    approvals: Mapped[list["ApprovalRequest"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
    )
    actions: Mapped[list["AgentAction"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
    )

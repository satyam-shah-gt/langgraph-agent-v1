import enum
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Enum, ForeignKey, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, uuid_pk

if TYPE_CHECKING:
    from app.models.workspace import Workspace
    from app.models.conversation_session import ConversationSession
    from app.models.approval_request import ApprovalRequest


class AgentActionStatus(str, enum.Enum):
    planned = "planned"
    awaiting_approval = "awaiting_approval"
    approved = "approved"
    rejected = "rejected"
    executed = "executed"
    failed = "failed"


class AgentAction(Base, TimestampMixin):
    __tablename__ = "agent_actions"

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("conversation_sessions.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    approval_request_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("approval_requests.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    target_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, nullable=True, index=True
    )

    action_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    target_table: Mapped[str | None] = mapped_column(String(100), nullable=True)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[AgentActionStatus] = mapped_column(
        Enum(AgentActionStatus, name="agent_action_status"),
        default=AgentActionStatus.planned,
        nullable=False,
        index=True,
    )
    error: Mapped[str | None] = mapped_column(String(2000), nullable=True)

    workspace: Mapped["Workspace"] = relationship()
    session: Mapped["ConversationSession | None"] = relationship()
    approval_request: Mapped["ApprovalRequest | None"] = relationship()

"""Long-term memory: per-user key-value preferences and patterns."""
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, String, Text, Uuid, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, uuid_pk

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.conversation_session import ConversationSession


class UserMemory(Base, TimestampMixin):
    """A single key-value preference or learned pattern for a user."""

    __tablename__ = "user_memories"
    __table_args__ = (
        UniqueConstraint("user_id", "key", name="uq_user_memory_key"),
        Index("ix_user_memories_user", "user_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    key: Mapped[str] = mapped_column(String(200), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(
        String(50), default="preference", nullable=False, index=True
    )
    confidence: Mapped[float] = mapped_column(default=1.0, nullable=False)
    source_session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("conversation_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )

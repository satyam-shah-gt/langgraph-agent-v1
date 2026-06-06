import enum
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Enum, ForeignKey, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, uuid_pk

if TYPE_CHECKING:
    from app.models.workspace import Workspace


class ToolProvider(str, enum.Enum):
    google_sheets = "google_sheets"
    google_calendar = "google_calendar"
    gmail = "gmail"
    notion = "notion"
    internal = "internal"


class ToolConnection(Base, TimestampMixin):
    __tablename__ = "tool_connections"

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    provider: Mapped[ToolProvider] = mapped_column(
        Enum(ToolProvider, name="tool_provider"), nullable=False
    )
    account_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    credentials: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    workspace: Mapped["Workspace"] = relationship()

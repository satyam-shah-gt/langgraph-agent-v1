from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, EmailStr, StringConstraints

from app.schemas.common import TimestampedModel

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class ClientCreate(BaseModel):
    name: NonEmptyStr
    email: EmailStr | None = None
    phone: str | None = None
    company: str | None = None
    notes: str | None = None


class ClientUpdate(BaseModel):
    name: NonEmptyStr | None = None
    email: EmailStr | None = None
    phone: str | None = None
    company: str | None = None
    notes: str | None = None


class ClientOut(TimestampedModel):
    id: UUID
    workspace_id: UUID
    name: str
    email: str | None
    phone: str | None
    company: str | None
    notes: str | None

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, StringConstraints
from typing_extensions import Annotated

MemoryCategory = Literal["preference", "pattern", "rule", "fact"]


class MemoryOut(BaseModel):
    id: str
    key: str
    value: str
    category: str
    confidence: float
    created_at: datetime
    updated_at: datetime


class MemoryCreate(BaseModel):
    key: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    value: Annotated[str, StringConstraints(min_length=1)]
    category: MemoryCategory = Field(default="preference")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class MemoryUpdate(BaseModel):
    value: Annotated[str, StringConstraints(min_length=1)]
    category: MemoryCategory | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)

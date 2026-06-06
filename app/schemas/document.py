from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, StringConstraints
from typing_extensions import Annotated


class DocumentCreate(BaseModel):
    title: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    content: Annotated[str, StringConstraints(min_length=1)]
    source: Annotated[str, StringConstraints(max_length=500)] | None = None


class DocumentChunkOut(BaseModel):
    chunk_id: str
    document_id: str
    chunk_index: int
    content: str
    score: float | None = None


class DocumentOut(BaseModel):
    id: str
    workspace_id: str
    title: str
    source: str | None
    content: str
    chunk_count: int
    created_at: datetime
    updated_at: datetime


class DocumentSummary(BaseModel):
    id: str
    workspace_id: str
    title: str
    source: str | None
    chunk_count: int
    created_at: datetime
    updated_at: datetime


class SearchRequest(BaseModel):
    query: Annotated[str, StringConstraints(min_length=1)]
    top_k: int = Field(default=5, ge=1, le=25)


class SearchResponse(BaseModel):
    query: str
    results: list[DocumentChunkOut]


class ReadDocumentResponse(BaseModel):
    document_id: str
    title: str
    chunks: list[dict[str, Any]]

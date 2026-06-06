"""Document endpoints: upload, list, search, read, delete."""
from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.deps import CurrentUserDep
from app.logging_config import get_logger, timer
from app.schemas.document import (
    DocumentCreate,
    DocumentOut,
    DocumentSummary,
    ReadDocumentResponse,
    SearchRequest,
    SearchResponse,
)
from app.services import documents as doc_service

router = APIRouter(prefix="/documents", tags=["documents"])
log = get_logger(__name__)


def _to_summary(d) -> DocumentSummary:
    return DocumentSummary(
        id=str(d.id),
        workspace_id=str(d.workspace_id),
        title=d.title,
        source=d.source,
        chunk_count=d.chunk_count,
        created_at=d.created_at,
        updated_at=d.updated_at,
    )


def _to_full(d) -> DocumentOut:
    return DocumentOut(
        id=str(d.id),
        workspace_id=str(d.workspace_id),
        title=d.title,
        source=d.source,
        content=d.content,
        chunk_count=d.chunk_count,
        created_at=d.created_at,
        updated_at=d.updated_at,
    )


@router.get("", response_model=list[DocumentSummary])
async def list_documents(current_user=CurrentUserDep):
    rows = await doc_service.list_documents(current_user.workspace_id)
    log.info("list documents", extra={"count": len(rows), "workspace_id": str(current_user.workspace_id)})
    return [_to_summary(d) for d in rows]


@router.post("", response_model=DocumentOut, status_code=201)
async def create_document(
    payload: DocumentCreate,
    current_user=CurrentUserDep,
):
    with timer(log, "api.create_document", title=payload.title):
        try:
            doc = await doc_service.create_document(
                workspace_id=current_user.workspace_id,
                title=payload.title,
                content=payload.content,
                source=payload.source,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _to_full(doc)


@router.post("/upload", response_model=DocumentOut, status_code=201)
async def upload_document(
    title: Annotated[str, Form(min_length=1, max_length=500)],
    file: UploadFile = File(...),
    current_user=CurrentUserDep,
):
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    with timer(log, "api.upload_document", title=title, bytes=len(data)):
        try:
            doc = await doc_service.create_document_from_bytes(
                workspace_id=current_user.workspace_id,
                title=title,
                data=data,
                source=file.filename or "upload",
                content_type=file.content_type,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _to_full(doc)


@router.post("/search", response_model=SearchResponse)
async def search_documents(
    payload: SearchRequest,
    current_user=CurrentUserDep,
):
    results = await doc_service.search_documents(
        workspace_id=current_user.workspace_id,
        query=payload.query,
        top_k=payload.top_k,
    )
    return SearchResponse(
        query=payload.query,
        results=[{**r, "score": r.get("score", 0.0)} for r in results],
    )


@router.get("/{document_id}", response_model=DocumentOut)
async def get_document(
    document_id: UUID,
    current_user=CurrentUserDep,
):
    doc = await doc_service.get_document(current_user.workspace_id, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return _to_full(doc)


@router.get("/{document_id}/chunks", response_model=ReadDocumentResponse)
async def get_document_chunks(
    document_id: UUID,
    current_user=CurrentUserDep,
):
    doc = await doc_service.get_document(current_user.workspace_id, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    chunks = await doc_service.read_document_chunks(current_user.workspace_id, document_id)
    return ReadDocumentResponse(
        document_id=str(document_id),
        title=doc.title,
        chunks=chunks,
    )


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: UUID,
    current_user=CurrentUserDep,
):
    ok = await doc_service.delete_document(current_user.workspace_id, document_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Document not found")
    log.info("document deleted", extra={"doc_id": str(document_id)})
    return None

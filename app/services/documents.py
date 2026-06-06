"""Document service: ingest, search, compare, summarise, extract.

Documents are chunked with a recursive character splitter, embedded with
OpenAI's `text-embedding-3-small`, and stored as JSONB vectors. Search uses
cosine similarity computed in Python. Compare / summarise / extract are
LLM-driven and use the existing chat LLM.
"""
from __future__ import annotations

import hashlib
import io
import uuid
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
from sqlalchemy import delete, select

from app.database import SessionLocal
from app.logging_config import get_logger, timer
from app.models import Document, DocumentChunk
from app.services.embeddings import cosine_similarity, embed_query, embed_texts

log = get_logger(__name__)

CHUNK_SIZE = 800
CHUNK_OVERLAP = 120


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _read_pdf(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    parts: list[str] = []
    for page in reader.pages:
        try:
            parts.append(page.extract_text() or "")
        except Exception:  # noqa: BLE001
            parts.append("")
    return "\n\n".join(parts).strip()


def _split(text: str) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", ". ", "? ", "! ", " ", ""],
    )
    return [c.strip() for c in splitter.split_text(text) if c.strip()]


async def create_document(
    workspace_id: uuid.UUID,
    title: str,
    content: str,
    source: str | None = None,
) -> Document:
    """Create a document, chunk + embed it, and persist everything."""
    content = content.strip()
    if not content:
        raise ValueError("Document content is empty")
    h = _content_hash(content)
    log.info("create_document", extra={"title": title, "len": len(content)})
    async with SessionLocal() as session:
        existing = await session.scalar(
            select(Document).where(
                Document.workspace_id == workspace_id,
                Document.content_hash == h,
            )
        )
        if existing is not None:
            log.info("document already exists", extra={"doc_id": str(existing.id)})
            return existing

        doc = Document(
            workspace_id=workspace_id,
            title=title,
            source=source,
            content=content,
            content_hash=h,
            chunk_count=0,
        )
        session.add(doc)
        await session.flush()

        chunks = _split(content)
        with timer(log, "embed.ingest", chunks=len(chunks), doc_id=str(doc.id)):
            embeddings = await embed_texts(chunks)

        for idx, (chunk_text, emb) in enumerate(zip(chunks, embeddings)):
            session.add(
                DocumentChunk(
                    workspace_id=workspace_id,
                    document_id=doc.id,
                    chunk_index=idx,
                    content=chunk_text,
                    embedding=emb,
                    token_count=len(chunk_text.split()),
                )
            )
        doc.chunk_count = len(chunks)
        await session.commit()
        await session.refresh(doc)
        log.info("document indexed", extra={"doc_id": str(doc.id), "chunks": len(chunks)})
        return doc


async def create_document_from_bytes(
    workspace_id: uuid.UUID,
    title: str,
    data: bytes,
    source: str,
    content_type: str | None = None,
) -> Document:
    if content_type == "application/pdf" or source.lower().endswith(".pdf"):
        text = _read_pdf(data)
    else:
        text = data.decode("utf-8", errors="ignore")
    return await create_document(workspace_id=workspace_id, title=title, content=text, source=source)


async def list_documents(workspace_id: uuid.UUID) -> list[Document]:
    async with SessionLocal() as session:
        rows = await session.scalars(
            select(Document)
            .where(Document.workspace_id == workspace_id)
            .order_by(Document.created_at.desc())
            .limit(200)
        )
        return list(rows)


async def get_document(workspace_id: uuid.UUID, document_id: uuid.UUID) -> Document | None:
    async with SessionLocal() as session:
        return await session.scalar(
            select(Document).where(
                Document.id == document_id,
                Document.workspace_id == workspace_id,
            )
        )


async def search_documents(
    workspace_id: uuid.UUID,
    query: str,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Return top-k chunks most similar to the query for this workspace.

    TODO: when workspaces grow past a few thousand chunks, load all
    embeddings into memory and score in Python will OOM. Migrate to
    pgvector (HNSW index) or a dedicated vector store. For now this
    is fine for the MVP.
    """
    query = query.strip()
    if not query:
        return []
    with timer(log, "search", workspace_id=str(workspace_id), q=query[:60]):
        async with SessionLocal() as session:
            rows = await session.scalars(
                select(DocumentChunk).where(DocumentChunk.workspace_id == workspace_id)
            )
            chunks = list(rows)
        if not chunks:
            return []
        q_vec = await embed_query(query)
        scored = [
            (cosine_similarity(q_vec, c.embedding), c) for c in chunks
        ]
        scored.sort(key=lambda x: x[0], reverse=True)
        top = scored[: max(1, top_k)]
        results = [
            {
                "chunk_id": str(c.id),
                "document_id": str(c.document_id),
                "chunk_index": c.chunk_index,
                "content": c.content,
                "score": round(score, 4),
            }
            for score, c in top
            if score > 0
        ]
    log.info("search done", extra={"hits": len(results), "chunks": len(chunks)})
    return results


async def read_document_chunks(
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    chunk_range: tuple[int, int] | None = None,
) -> list[dict[str, Any]]:
    async with SessionLocal() as session:
        stmt = (
            select(DocumentChunk)
            .where(
                DocumentChunk.workspace_id == workspace_id,
                DocumentChunk.document_id == document_id,
            )
            .order_by(DocumentChunk.chunk_index)
        )
        rows = list(await session.scalars(stmt))
    if chunk_range is not None:
        start, end = chunk_range
        rows = [c for c in rows if start <= c.chunk_index <= end]
    return [
        {
            "chunk_id": str(c.id),
            "chunk_index": c.chunk_index,
            "content": c.content,
        }
        for c in rows
    ]


async def delete_document(workspace_id: uuid.UUID, document_id: uuid.UUID) -> bool:
    async with SessionLocal() as session:
        result = await session.execute(
            delete(Document).where(
                Document.id == document_id,
                Document.workspace_id == workspace_id,
            )
        )
        await session.commit()
        return result.rowcount > 0


__all__ = [
    "create_document",
    "create_document_from_bytes",
    "delete_document",
    "get_document",
    "list_documents",
    "read_document_chunks",
    "search_documents",
]

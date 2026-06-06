"""Embedding generation and simple in-process vector index.

Embeddings are produced via OpenAI's `text-embedding-3-small` (1536 dims).
Similarity search is done in Python over JSONB-stored vectors; this is
deliberately simple so we do not need the pgvector extension in the MVP.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Sequence

from langchain_openai import OpenAIEmbeddings

from app.config import settings
from app.logging_config import get_logger

log = get_logger(__name__)

EMBEDDING_DIM = 1536
EMBEDDING_MODEL = "text-embedding-3-small"


@lru_cache
def get_embedder() -> OpenAIEmbeddings:
    return OpenAIEmbeddings(
        model=EMBEDDING_MODEL,
        api_key=settings.openai_api_key,
        dimensions=EMBEDDING_DIM,
    )


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


async def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    embedder = get_embedder()
    vectors = await embedder.aembed_documents(texts)
    if vectors and len(vectors[0]) != EMBEDDING_DIM:
        log.warning("embedding dim mismatch", extra={"got": len(vectors[0]), "expected": EMBEDDING_DIM})
    return vectors


async def embed_query(text: str) -> list[float]:
    embedder = get_embedder()
    vec = await embedder.aembed_query(text)
    if len(vec) != EMBEDDING_DIM:
        log.warning("query embedding dim mismatch", extra={"got": len(vec), "expected": EMBEDDING_DIM})
    return vec

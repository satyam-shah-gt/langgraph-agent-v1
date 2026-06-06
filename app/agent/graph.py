"""LangGraph workflow definition for the AI Operations Agent."""
from __future__ import annotations

from contextlib import asynccontextmanager
from functools import lru_cache
from typing import AsyncIterator

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph

from app.agent.nodes import (
    action_planner,
    context_loader,
    db_read,
    db_write,
    document_action,
    external_tool,
    final_response,
    human_approval,
    intent_classifier,
    memory_read,
    memory_write,
    rag_retrieval,
)
from app.agent.routing import (
    DB_READ,
    DB_WRITE,
    DOCUMENT_ACTION,
    EXTERNAL_TOOL,
    FINAL_RESPONSE,
    HUMAN_APPROVAL,
    MEMORY_READ,
    MEMORY_WRITE,
    RAG_RETRIEVAL,
    route_after_approval,
    route_after_intent,
    route_after_planner,
)
from app.agent.state import AgentState
from app.config import settings


def _to_asyncpg_url(url: str) -> str:
    """Normalise a SQLAlchemy URL to one psycopg3 (used by langgraph's
    ``from_conn_string``) understands.

    langgraph's ``AsyncPostgresSaver`` uses psycopg3 under the hood, so it
    does NOT understand the ``+asyncpg`` or ``+psycopg2`` SQLAlchemy driver
    suffixes. Strip the suffix; psycopg3 handles the async connection
    internally.
    """
    if url.startswith("postgresql+asyncpg://"):
        return url.replace("postgresql+asyncpg://", "postgresql://", 1)
    if url.startswith("postgresql+psycopg2://"):
        return url.replace("postgresql+psycopg2://", "postgresql://", 1)
    return url


def _build_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    graph.add_node("context_loader", context_loader)
    graph.add_node("memory_read", memory_read)
    graph.add_node("intent_classifier", intent_classifier)
    graph.add_node("rag_retrieval", rag_retrieval)
    graph.add_node("document_action", document_action)
    graph.add_node("db_read", db_read)
    graph.add_node("action_planner", action_planner)
    graph.add_node("human_approval", human_approval)
    graph.add_node("db_write", db_write)
    graph.add_node("external_tool", external_tool)
    graph.add_node("final_response", final_response)
    graph.add_node("memory_write", memory_write)

    graph.add_edge(START, "context_loader")
    graph.add_edge("context_loader", MEMORY_READ)
    graph.add_edge(MEMORY_READ, "intent_classifier")

    graph.add_conditional_edges(
        "intent_classifier",
        route_after_intent,
        {
            RAG_RETRIEVAL: RAG_RETRIEVAL,
            DOCUMENT_ACTION: DOCUMENT_ACTION,
            DB_READ: DB_READ,
            FINAL_RESPONSE: FINAL_RESPONSE,
            "action_planner": "action_planner",
        },
    )

    graph.add_edge("rag_retrieval", "final_response")
    graph.add_edge("db_read", "final_response")
    graph.add_edge("document_action", "final_response")

    graph.add_conditional_edges(
        "action_planner",
        route_after_planner,
        {
            "human_approval": HUMAN_APPROVAL,
            "db_write": DB_WRITE,
            "external_tool": EXTERNAL_TOOL,
            "final_response": FINAL_RESPONSE,
        },
    )

    graph.add_conditional_edges(
        "human_approval",
        route_after_approval,
        {
            "db_write": DB_WRITE,
            "external_tool": EXTERNAL_TOOL,
            "final_response": FINAL_RESPONSE,
        },
    )

    graph.add_edge("db_write", "final_response")
    graph.add_edge("external_tool", "final_response")
    graph.add_edge("final_response", MEMORY_WRITE)
    graph.add_edge(MEMORY_WRITE, END)

    return graph


@lru_cache
def get_checkpointer_url() -> str:
    return _to_asyncpg_url(settings.database_url)


def make_compiled_graph(checkpointer: AsyncPostgresSaver):
    graph = _build_graph()
    return graph.compile(checkpointer=checkpointer, interrupt_before=["human_approval"])


@asynccontextmanager
async def open_checkpointer() -> AsyncIterator[AsyncPostgresSaver]:
    """Open a long-lived AsyncPostgresSaver and ensure the schema exists.

    `from_conn_string` returns an async context manager that owns the
    underlying connection. We drive it manually via `__aenter__/__aexit__` so
    the checkpointer can live for the entire app lifetime.
    """
    url = get_checkpointer_url()
    cm = AsyncPostgresSaver.from_conn_string(url)
    saver = await cm.__aenter__()
    try:
        await saver.setup()
        yield saver
    finally:
        await cm.__aexit__(None, None, None)


"""Document action node: read / compare / summarise / extract / search.

The intent classifier sets `detected_intent = DOCUMENT_OPERATION` and the
router sends the state here directly (bypassing the action planner). This
node then uses the LLM to pick the concrete `action_type` and gather the
document ids it needs, then executes the operation.
"""
from __future__ import annotations

import json
import uuid
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.agent.llm import get_llm
from app.agent.logging import log_node_io
from app.agent.state import AgentState
from app.logging_config import get_logger
from app.services.documents import (
    get_document,
    list_documents,
    read_document_chunks,
    search_documents,
)

log = get_logger(__name__)

COMP_READ = "document_read"
COMP_COMPARE = "document_compare"
COMP_SUMMARISE = "document_summarise"
COMP_EXTRACT = "document_extract"
COMP_SEARCH = "document_search"

ALL_ACTIONS = {COMP_READ, COMP_COMPARE, COMP_SUMMARISE, COMP_EXTRACT, COMP_SEARCH}

COMPARE_PROMPT = """You are comparing two or more documents. Identify:
1. The main topic of each document.
2. Key similarities between them.
3. Key differences (content, claims, dates, numbers, conclusions).
4. Anything that conflicts directly.

Be specific and quote short phrases when relevant.

Documents:
{docs}

Question / focus: {focus}
"""

SUMMARISE_PROMPT = """Summarise the following document. Include:
- One-line summary.
- Key points (3-7 bullets).
- Any action items, dates, or numbers worth highlighting.
- Keep it concise.

Document:
{content}
"""

EXTRACT_PROMPT = """Extract structured information from the following document.
Return JSON with the fields the user asked for. If a field is not present,
use null. Do not invent values.

Field list: {fields}

Document:
{content}
"""

PLAN_PROMPT = """You are routing a document operation. Given the user's message and
the available documents, decide what to do.

Return strict JSON with fields:
- action_type: one of "document_read", "document_compare", "document_summarise", "document_extract", "document_search"
- document_id: the id (string) of a single document, if applicable
- document_ids: list of document ids (string), if the action needs multiple
- fields: list of field names, only for "document_extract"
- focus: a short string describing the user's focus or question (used as a prompt hint)

Rules:
- Use "document_compare" when the user wants to compare or contrast documents.
- Use "document_summarise" for summaries, TLDRs, key points.
- Use "document_extract" when the user wants structured fields (dates, names, numbers, etc.).
- Use "document_read" when the user wants the full content of one document.
- Use "document_search" when the user just wants relevant snippets.
- If you can identify the relevant document(s) from the titles below, include their id(s).
  If you cannot, leave the id field(s) empty — a fallback search will be used.

Available documents (id, title):
{available}

User message: {message}
"""


async def _plan(state: AgentState, config, available: list[tuple[uuid.UUID, str]]) -> dict[str, Any]:
    if not available:
        return {"action_type": COMP_SEARCH, "focus": state.get("user_message", "")}
    avail_block = "\n".join(f"- {did} :: {title}" for did, title in available[:50])
    llm = get_llm()
    response = await llm.ainvoke(
        [
            SystemMessage(
                content=PLAN_PROMPT.format(
                    available=avail_block or "(no documents indexed)",
                    message=state.get("user_message", ""),
                )
            ),
            HumanMessage(content="Plan this document operation."),
        ],
        config=config,
    )
    raw = (response.content or "").strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    try:
        plan = json.loads(raw)
    except json.JSONDecodeError:
        return {"action_type": COMP_SEARCH, "focus": state.get("user_message", "")}
    if plan.get("action_type") not in ALL_ACTIONS:
        plan["action_type"] = COMP_SEARCH
    return plan


async def _gather_chunks(workspace_id: uuid.UUID, document_id: uuid.UUID) -> str:
    chunks = await read_document_chunks(workspace_id, document_id)
    return "\n\n".join(c["content"] for c in chunks)


async def document_action(state: AgentState, config) -> dict[str, Any]:
    workspace_id_str = state.get("workspace_id", "")
    if not workspace_id_str:
        return {"final_response": "I need a workspace to operate on documents."}
    workspace_id = uuid.UUID(workspace_id_str)

    docs = await list_documents(workspace_id)
    available: list[tuple[uuid.UUID, str]] = [(d.id, d.title) for d in docs]
    log.info(
        "node=document_action",
        extra={"workspace_id": str(workspace_id), "doc_count": len(available)},
    )

    # Pre-populated plan? (set by the action_planner or memory)
    pre_plan = state.get("planned_action") or {}
    pre_action = pre_plan.get("action_type") if pre_plan.get("action_type", "").startswith("document_") else None
    if pre_action and pre_action in ALL_ACTIONS:
        plan = {
            "action_type": pre_action,
            "document_id": pre_plan.get("payload", {}).get("document_id") if pre_plan.get("payload") else None,
            "document_ids": pre_plan.get("payload", {}).get("document_ids") if pre_plan.get("payload") else None,
            "fields": pre_plan.get("payload", {}).get("fields") if pre_plan.get("payload") else None,
            "focus": pre_plan.get("payload", {}).get("focus") if pre_plan.get("payload") else None,
        }
    else:
        plan = await _plan(state, config, available)

    action_type = plan.get("action_type") or COMP_SEARCH
    focus = plan.get("focus") or state.get("user_message", "")

    if action_type == COMP_READ:
        doc_id_str = plan.get("document_id")
        if not doc_id_str:
            # pick the most recent doc as a fallback
            if available:
                doc_id_str = str(available[0][0])
            else:
                return {"final_response": "I could not identify a document to read."}
        try:
            doc_id = uuid.UUID(str(doc_id_str))
        except (TypeError, ValueError):
            return {"final_response": f"'{doc_id_str}' is not a valid document id."}
        doc = await get_document(workspace_id, doc_id)
        if doc is None:
            return {"final_response": f"Document {doc_id_str} not found in this workspace."}
        body = await _gather_chunks(workspace_id, doc_id)
        log_node_io(log, "document_read", {"doc_id": doc_id_str, "chars": len(body)})
        return {
            "planned_action": {
                "action_type": COMP_READ,
                "payload": {"document_id": doc_id_str},
                "summary": f"Read document '{doc.title}'",
                "approval_required": False,
            },
            "action_result": {"document_id": doc_id_str, "title": doc.title, "chars": len(body)},
            "retrieved_documents": [{"document_id": doc_id_str, "title": doc.title, "content": body[:1500]}],
            "final_response": f"--- {doc.title} ---\n\n{body}" if len(body) < 4000 else f"--- {doc.title} ---\n\n{body[:4000]}\n\n[truncated; document has {len(body)} chars]",
        }

    if action_type == COMP_COMPARE:
        doc_ids = plan.get("document_ids") or []
        if not doc_ids and plan.get("document_id"):
            doc_ids = [plan["document_id"]]
        # If still none, try the most recent two
        if not doc_ids and len(available) >= 2:
            doc_ids = [str(available[0][0]), str(available[1][0])]
        if not isinstance(doc_ids, list) or len(doc_ids) < 2:
            return {"final_response": "To compare documents I need at least two document ids."}
        docs_text: list[str] = []
        valid_ids: list[str] = []
        for d in doc_ids:
            try:
                did = uuid.UUID(str(d))
            except (TypeError, ValueError):
                continue
            doc = await get_document(workspace_id, did)
            if doc is None:
                continue
            body = await _gather_chunks(workspace_id, did)
            docs_text.append(f"### {doc.title} (id={did})\n{body}")
            valid_ids.append(str(did))
        if len(docs_text) < 2:
            return {"final_response": "I could not load at least two documents to compare."}
        llm = get_llm()
        response = await llm.ainvoke(
            [
                SystemMessage(
                    content=COMPARE_PROMPT.format(
                        docs="\n\n".join(docs_text),
                        focus=focus or "Compare them on the main differences and similarities.",
                    )
                ),
                HumanMessage(content=focus or "Compare these documents."),
            ],
            config=config,
        )
        log_node_io(log, "document_compare", {"docs": len(docs_text)})
        return {
            "planned_action": {
                "action_type": COMP_COMPARE,
                "payload": {"document_ids": valid_ids, "focus": focus},
                "summary": f"Compare {len(valid_ids)} documents",
                "approval_required": False,
            },
            "action_result": {"document_ids": valid_ids, "compared": len(docs_text)},
            "final_response": (response.content or "").strip() or "Comparison complete.",
        }

    if action_type == COMP_SUMMARISE:
        doc_id_str = plan.get("document_id")
        if not doc_id_str and available:
            doc_id_str = str(available[0][0])
        if not doc_id_str:
            return {"final_response": "I need a document to summarise."}
        try:
            doc_id = uuid.UUID(str(doc_id_str))
        except (TypeError, ValueError):
            return {"final_response": f"'{doc_id_str}' is not a valid document id."}
        doc = await get_document(workspace_id, doc_id)
        if doc is None:
            return {"final_response": f"Document {doc_id_str} not found in this workspace."}
        body = await _gather_chunks(workspace_id, doc_id)
        llm = get_llm()
        response = await llm.ainvoke(
            [
                SystemMessage(content=SUMMARISE_PROMPT.format(content=body)),
                HumanMessage(content=f"Summarise '{doc.title}'."),
            ],
            config=config,
        )
        log_node_io(log, "document_summarise", {"doc_id": doc_id_str, "chars": len(body)})
        return {
            "planned_action": {
                "action_type": COMP_SUMMARISE,
                "payload": {"document_id": doc_id_str},
                "summary": f"Summarise document '{doc.title}'",
                "approval_required": False,
            },
            "action_result": {"document_id": doc_id_str, "title": doc.title},
            "final_response": (response.content or "").strip() or "Summary complete.",
        }

    if action_type == COMP_EXTRACT:
        doc_id_str = plan.get("document_id")
        fields = plan.get("fields") or []
        if not doc_id_str and available:
            doc_id_str = str(available[0][0])
        if not doc_id_str:
            return {"final_response": "I need a document to extract from."}
        try:
            doc_id = uuid.UUID(str(doc_id_str))
        except (TypeError, ValueError):
            return {"final_response": f"'{doc_id_str}' is not a valid document id."}
        doc = await get_document(workspace_id, doc_id)
        if doc is None:
            return {"final_response": f"Document {doc_id_str} not found in this workspace."}
        body = await _gather_chunks(workspace_id, doc_id)
        llm = get_llm()
        response = await llm.ainvoke(
            [
                SystemMessage(
                    content=EXTRACT_PROMPT.format(
                        content=body,
                        fields=", ".join(fields) if fields else "all relevant structured fields",
                    )
                ),
                HumanMessage(content=f"Extract from '{doc.title}'."),
            ],
            config=config,
        )
        raw = (response.content or "").strip()
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = None
        log_node_io(log, "document_extract", {"doc_id": doc_id_str, "fields": fields})
        return {
            "planned_action": {
                "action_type": COMP_EXTRACT,
                "payload": {"document_id": doc_id_str, "fields": fields},
                "summary": f"Extract structured fields from '{doc.title}'",
                "approval_required": False,
            },
            "action_result": {"document_id": doc_id_str, "fields": fields, "extracted": parsed},
            "final_response": (
                json.dumps(parsed, indent=2) if parsed is not None
                else raw or "Extraction complete."
            ),
        }

    # Fallback: semantic search over the workspace's chunks.
    results = await search_documents(workspace_id=workspace_id, query=state.get("user_message", ""), top_k=5)
    body = "\n\n".join(f"[{r['score']:.2f}] {r['content']}" for r in results)
    log_node_io(log, "document_search_fallback", {"hits": len(results)})
    return {
        "retrieved_documents": results,
        "final_response": body or "No relevant documents found.",
    }


__all__ = [
    "document_action",
    "COMP_COMPARE",
    "COMP_EXTRACT",
    "COMP_READ",
    "COMP_SEARCH",
    "COMP_SUMMARISE",
]

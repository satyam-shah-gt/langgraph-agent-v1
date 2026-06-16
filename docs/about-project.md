# AI Operations Agent - Project Overview

## What is this project?

An **AI Operations Agent** built with LangGraph and FastAPI. The agent can understand user requests, route them through a stateful workflow, query a database, take actions, and pause for human approval before doing anything risky.

The reference design is in [`project-plan.md`](./project-plan.md).

---

## Goal of MVP

A working backend where a user can send a message to the agent and the agent can:

1. Understand the user request.
2. Decide whether it is a question, task, database action, document lookup, or external action.
3. Read from the database.
4. (Optional) Retrieve documents.
5. Plan a safe action.
6. Pause for human approval before risky actions.
7. Continue from where it left off after approval.
8. Return a clean final response.

---

## High-level architecture

```text
User Interface (out of scope for now)
        |
        v
FastAPI Backend
   - API routes (chat, approval, sessions, tasks, clients, etc.)
   - LangGraph Runner (executes the agent workflow)
        |
        v
LangGraph Workflow (operations agent)
   - Intent Classifier
   - Context Loader
   - RAG Retrieval
   - DB Read
   - Action Planner
   - Human Approval (interrupt-based)
   - DB Write
   - External Tool
   - Final Response
   - Memory Update
        |
        v
Storage
   - PostgreSQL (app data)
   - LangGraph checkpoints (graph state, thread_id)
```

---

## Tech stack (latest stable)

| Layer | Tool | Version |
| --- | --- | --- |
| Web framework | FastAPI | 0.136.3 |
| ASGI server | Uvicorn | 0.49.0 |
| ORM | SQLAlchemy (async) | 2.0.50 |
| Migrations | Alembic | 1.18.4 |
| Postgres driver | asyncpg | 0.31.0 |
| Validation | Pydantic | 2.13.4 |
| Settings | pydantic-settings | 2.14.1 |
| Agent | LangGraph | 1.2.4 |
| LangChain | langchain | 1.3.4 |
| LangChain OpenAI | langchain-openai | 1.2.2 |
| Graph checkpoints | langgraph-checkpoint-postgres | 3.1.0 |

> **Auth is intentionally skipped for now.** All endpoints will assume a `user_id` and `workspace_id` are passed in the request (or via a stub dependency) so we can focus on the agent logic.

---

## Project layout

```text
langgraph/
  app/
    main.py                  # FastAPI entry point
    config.py                # Settings (env-driven)
    database.py              # Async engine + session
    deps.py                  # Reusable FastAPI dependencies

    models/                  # SQLAlchemy ORM models
      base.py
      user.py
      workspace.py
      client.py
      task.py
      message.py
      document.py
      tool_connection.py
      agent_action.py
      approval_request.py
      conversation_session.py

    schemas/                 # Pydantic request/response schemas
      common.py
      chat.py
      task.py
      client.py
      approval.py

    api/                     # FastAPI routers
      chat.py
      sessions.py
      tasks.py
      clients.py
      approvals.py
      health.py

    agent/                   # LangGraph agent
      state.py               # AgentState TypedDict
      graph.py               # Compiled graph
      nodes/
        context_loader.py
        intent_classifier.py
        rag_retrieval.py
        db_read.py
        action_planner.py
        human_approval.py
        db_write.py
        external_tool.py
        final_response.py
        memory_update.py
      routing.py             # Conditional edges
      prompts.py             # Prompt templates
      llm.py                 # LLM factory

    services/                # Reusable business services
      task_service.py
      client_service.py

  alembic/
    env.py                   # Async-aware env
    versions/                # Migration scripts
  alembic.ini

  docs/
    about-project.md
    important-notes.md
    working-tasks.md
    project-plan.md

  requirements.txt
  .env.example
  README.md
```

---

## LangGraph workflow (MVP)

```text
START
  -> context_loader
  -> intent_classifier
  -> (conditional edge)
       | QUESTION            -> final_response
       | DOCUMENT_SEARCH     -> rag_retrieval      -> final_response
       | DATABASE_QUERY      -> db_read            -> final_response
       | CREATE_TASK / UPDATE_TASK
       | SEND_MESSAGE / SCHEDULE_EVENT
                             -> action_planner
                             -> human_approval   (interrupt here)
                             -> db_write / external_tool
                             -> final_response
       | NEEDS_CLARIFICATION -> final_response
  -> memory_update
END
```

Human approval is implemented with a LangGraph **interrupt**. The graph pauses, persists the checkpoint, and resumes after the user sends back an `approve` or `reject` command.

---

## Database (high level)

Two storage concerns, kept separate:

1. **App tables** - normal CRUD data (users, workspaces, clients, tasks, etc.).
2. **LangGraph checkpoints** - managed by `langgraph-checkpoint-postgres` using a dedicated schema (e.g. `langgraph_checkpoints`) so it does not collide with app tables.

The initial migration will create:

- `users`
- `workspaces`
- `workspace_members`
- `clients`
- `tasks`
- `messages`
- `documents`
- `tool_connections`
- `agent_actions`
- `approval_requests`
- `conversation_sessions`

LangGraph checkpoint tables will be created by running the `langgraph-checkpoint-postgres` setup helper (we will call the official command instead of writing the SQL by hand).

# AI Operations Agent (Backend)

A FastAPI + LangGraph backend for an AI operations agent. Auth is intentionally
skipped in the MVP - all requests assume a stubbed-in user/workspace context.

> For the full architecture, see [`docs/about-project.md`](docs/about-project.md).
> For conventions, see [`docs/important-notes.md`](docs/important-notes.md).
> For the task checklist, see [`docs/working-tasks.md`](docs/working-tasks.md).
> The original product brief is in [`docs/project-plan.md`](docs/project-plan.md).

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
| Graph checkpoints | langgraph-checkpoint-postgres | 3.1.0 |

---

## Quick start

```bash
# 1. Create a virtualenv and install
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. Configure environment
cp .env.example .env
# (edit .env if needed; defaults assume the local DB below)

# 3. Apply migrations
.venv/bin/alembic upgrade head

# 4. Seed some demo data
PYTHONPATH=. .venv/bin/python scripts/seed.py

# 5. Run the API
PYTHONPATH=. .venv/bin/uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000/docs> for the interactive Swagger UI.

The default database URL is:

```
postgresql+asyncpg://langgraph_user:langgraph123@localhost:5433/test1_langgraph
```

---

## LangGraph workflow (MVP)

```text
START
  -> context_loader
  -> intent_classifier
  -> (conditional edge)
       | QUESTION             -> final_response
       | DOCUMENT_SEARCH      -> rag_retrieval     -> final_response
       | DATABASE_QUERY       -> db_read           -> final_response
       | CREATE_TASK / UPDATE_TASK / SEND_MESSAGE / SCHEDULE_EVENT
                                -> action_planner
                                -> human_approval   (interrupt)
                                -> db_write / external_tool
                                -> final_response
       | NEEDS_CLARIFICATION  -> final_response
  -> memory_update
END
```

The graph is defined in [`app/agent/graph.py`](app/agent/graph.py).
The shared state is a TypedDict in [`app/agent/state.py`](app/agent/state.py).
Routing helpers live in [`app/agent/routing.py`](app/agent/routing.py).

---

## API surface

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Liveness probe |
| POST | `/chat` | Send a message, run the graph (may return `awaiting_approval`) |
| GET | `/sessions/{id}/history` | List messages of a session |
| GET | `/sessions/{id}/state` | Inspect the current LangGraph state |
| POST | `/approvals/{id}/decide` | Approve or reject a pending action and resume the graph |
| GET / POST / PATCH | `/tasks` | Basic task CRUD (used to inspect data) |
| GET / POST / PATCH | `/clients` | Basic client CRUD (used to inspect data) |

### Example: run a chat turn

```bash
curl -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Create a task to follow up with Acme"}'
```

Response on first turn:

```json
{
  "session_id": 1,
  "thread_id": "user-1-ws-1-xxxxxxxx",
  "status": "awaiting_approval",
  "final_response": "I need your approval before I can proceed...",
  "pending_approval": {
    "id": 1,
    "action_type": "create_task",
    "summary": "Create task: Follow up with client",
    "payload": {"title": "Follow up with client", "priority": "medium"}
  }
}
```

### Example: approve the action

```bash
curl -X POST http://127.0.0.1:8000/approvals/1/decide \
  -H "Content-Type: application/json" \
  -d '{"decision": "approve"}'
```

The graph resumes from its checkpoint, runs `db_write`, and logs an
`agent_actions` row.

---

## LLM mode

`USE_MOCK_LLM=true` (default in `.env`) uses a deterministic fake LLM so you
can exercise every node without an OpenAI key. Set it to `false` and provide
`OPENAI_API_KEY` to talk to a real model.

The mock is intentionally simple (keyword-based intent + canned plans). It
exists to make the workflow runnable in dev and to power smoke tests.

---

## Migrations

```bash
# Generate a new migration after editing models
.venv/bin/alembic revision --autogenerate -m "add new column"

# Apply pending migrations
.venv/bin/alembic upgrade head

# Roll back one migration
.venv/bin/alembic downgrade -1
```

LangGraph checkpoint tables (`checkpoints`, `checkpoint_writes`,
`checkpoint_blobs`, `checkpoint_migrations`) are created automatically by
`AsyncPostgresSaver.setup()` at app startup, so no manual SQL is needed.

---

## Folder map

```text
app/
  main.py                # FastAPI app + lifespan
  config.py              # pydantic-settings
  database.py            # async engine + session
  deps.py                # stubbed auth dependencies

  models/                # SQLAlchemy ORM
  schemas/               # Pydantic request/response models
  api/                   # FastAPI routers
  agent/
    state.py             # AgentState TypedDict
    graph.py             # Compiled graph + checkpointer
    routing.py           # Conditional edge helpers
    prompts.py           # Prompt templates
    llm.py               # LLM factory (real or mock)
    nodes/               # One file per node
  services/              # Cross-cutting helpers (graph runtime, etc.)
alembic/                 # Async-aware migrations
docs/                    # Project documentation
scripts/seed.py          # Seed demo data
```

---

## What's intentionally not done yet

- Real authentication / authorization
- Real external tool integrations (Gmail, Sheets, Calendar, etc.)
- RAG / vector store
- Long-term memory beyond the in-state stub
- Multi-agent supervisor / swarm
- Production deployment (Docker, CI, observability)

See `docs/working-tasks.md` for the full list of follow-ups.

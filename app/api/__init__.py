from fastapi import APIRouter

from app.api import approvals, chat, clients, documents, health, memories, sessions, tasks

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(chat.router)
api_router.include_router(sessions.router)
api_router.include_router(approvals.router)
api_router.include_router(tasks.router)
api_router.include_router(clients.router)
api_router.include_router(documents.router)
api_router.include_router(memories.router)

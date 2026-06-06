from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import api_router
from app.config import settings
from app.logging_config import configure_logging, get_logger
from app.services import runtime

configure_logging()
log = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    log.info("app startup")
    await runtime.startup()
    try:
        yield
    finally:
        log.info("app shutdown")
        await runtime.shutdown()


def create_app() -> FastAPI:
    app = FastAPI(
        title="AI Operations Agent",
        version="0.2.0",
        description="LangGraph-powered operations agent (MVP).",
        lifespan=lifespan,
    )
    app.include_router(api_router)
    return app


app = create_app()

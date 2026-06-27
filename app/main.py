# app/main.py
"""Application entry point."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as pkg_version

from dotenv import load_dotenv
from fastapi import FastAPI, Request

from app.api.v1 import api_router
from app.core.config import settings
from app.core.logging import logger
from app.db.connection import check_database_connection, check_pgvector_extension, engine
from app.schemas import HealthResponse
from app.services.conflict_service import ConflictService
from app.services.embedding_service import EmbeddingService
from app.services.reviewer_service import ReviewerService

load_dotenv()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Lifespan event handler - runs on startup and shutdown."""
    logger.info("Application startup: Initializing services...")

    conflict_service = ConflictService()
    embedding_service = EmbeddingService()
    reviewer_service = ReviewerService(
        conflict_service=conflict_service,
        embedding_service=embedding_service,
    )

    app.state.conflict_service = conflict_service
    app.state.embedding_service = embedding_service
    app.state.reviewer_service = reviewer_service

    logger.info("Services initialized successfully.")

    if not await check_database_connection():
        logger.error("Failed to connect to database")
    else:
        logger.info("Database connection successful")

    if not await check_pgvector_extension():
        logger.error("pgvector extension not available")
    else:
        logger.info("pgvector extension available")

    yield

    logger.info("Application shutdown: Cleaning up resources...")
    await embedding_service.aclose()
    await engine.dispose()


app = FastAPI(
    title="Reviewer Matching System",
    description="AI-powered system for matching research grant applications with potential reviewers",
    lifespan=lifespan,
)


def _app_version() -> str:
    """Return the installed package version, or 'unknown' from an uninstalled checkout."""
    try:
        return pkg_version("reviewer-matching-system")
    except PackageNotFoundError:
        return "unknown"


@app.get("/health", response_model=HealthResponse)
async def health_check(request: Request) -> HealthResponse:
    db_connected = await check_database_connection()
    # Services are set up in the lifespan handler; a missing one means the app is not fully ready.
    embeddings_ready = getattr(request.app.state, "embedding_service", None) is not None
    return HealthResponse(
        status="healthy" if db_connected and embeddings_ready else "unhealthy",
        database="connected" if db_connected else "disconnected",
        embeddings="loaded" if embeddings_ready else "unavailable",
        version=_app_version(),
    )


app.include_router(api_router, prefix="/api/v1")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.api_host, port=settings.api_port, reload=True)

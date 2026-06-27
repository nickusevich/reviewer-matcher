# app/db/connection.py
"""Database connection management (async)."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.logging import logger


def _async_database_url(url: str) -> str:
    """Return ``url`` using the asyncpg driver required by SQLAlchemy's async engine.

    DATABASE_URL stays in plain ``postgresql://`` form so the sync tooling that shares it
    (yoyo migrations, the psycopg2-based import script) keeps working; we swap in the async
    driver only for the application's engine.
    """
    for sync_prefix in ("postgresql+psycopg2://", "postgresql://"):
        if url.startswith(sync_prefix):
            return "postgresql+asyncpg://" + url[len(sync_prefix) :]
    return url


logger.info("Initializing async database engine")

engine = create_async_engine(
    _async_database_url(settings.database_url),
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
    echo=False,
)

AsyncSessionLocal = async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)


@asynccontextmanager
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Context manager for sessions: commits on success, rolls back on error, always closes."""
    logger.debug("Creating new database session")
    async with AsyncSessionLocal() as db:
        try:
            yield db
            await db.commit()
            logger.debug("Database session committed successfully")
        except Exception as e:
            logger.error(f"Database session error, rolling back: {e}", exc_info=True)
            await db.rollback()
            raise


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency for database sessions."""
    logger.debug("Creating database session (generator)")
    async with AsyncSessionLocal() as db:
        yield db


async def check_database_connection() -> bool:
    """Test database connectivity."""
    logger.info("Checking database connection")
    try:
        async with get_db() as db:
            await db.execute(text("SELECT 1"))
        logger.info("Database connection successful")
        return True
    except Exception as e:
        logger.error(f"Database connection failed: {e}", exc_info=True)
        return False


async def check_pgvector_extension() -> bool:
    """Check if pgvector extension is installed."""
    logger.info("Checking pgvector extension")
    try:
        async with get_db() as db:
            result = await db.execute(
                text("SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname = 'vector')")
            )
            exists = result.scalar()
            if exists:
                logger.info("pgvector extension is installed")
            else:
                logger.warning("pgvector extension is NOT installed")
            return bool(exists)
    except Exception as e:
        logger.error(f"pgvector check failed: {e}", exc_info=True)
        return False

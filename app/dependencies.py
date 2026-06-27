# app/dependencies.py
"""FastAPI dependency injection."""

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.connection import get_db_session
from app.repositories.publication_repository import PublicationRepository
from app.services.conflict_service import ConflictService
from app.services.embedding_service import EmbeddingService
from app.services.reviewer_service import ReviewerService


def get_conflict_service(request: Request) -> ConflictService:
    """Get ConflictService from app state."""
    service: ConflictService | None = getattr(request.app.state, "conflict_service", None)
    if not service:
        raise HTTPException(status_code=503, detail="Conflict Service not ready")
    return service


def get_embedding_service(request: Request) -> EmbeddingService:
    """Get EmbeddingService from app state."""
    service: EmbeddingService | None = getattr(request.app.state, "embedding_service", None)
    if not service:
        raise HTTPException(status_code=503, detail="Embedding Service not ready")
    return service


def get_reviewer_service(request: Request) -> ReviewerService:
    """Get ReviewerService from app state."""
    service: ReviewerService | None = getattr(request.app.state, "reviewer_service", None)
    if not service:
        raise HTTPException(status_code=503, detail="Reviewer Service not ready")
    return service


def get_publication_repository(
    db: AsyncSession = Depends(get_db_session),
) -> PublicationRepository:
    """Get PublicationRepository with current database session."""
    return PublicationRepository(db)

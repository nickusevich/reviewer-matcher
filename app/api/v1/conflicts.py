# app/api/v1/conflicts.py
"""API endpoints for conflict checking."""

import redis.asyncio as redis
from fastapi import APIRouter, Depends, HTTPException

from app.cache.keys import conflicts_cache_key
from app.cache.redis import get_redis_client
from app.core.config import settings
from app.core.exceptions import PublicationNotFoundError
from app.core.logging import logger
from app.dependencies import get_publication_repository, get_reviewer_service
from app.repositories.publication_repository import PublicationRepository
from app.schemas import (
    ConflictCheckRequest,
    ConflictCheckResponse,
    ConflictDetail,
)
from app.services.reviewer_service import ReviewerService

CACHE_TTL_SECONDS = settings.cache_ttl_seconds

router = APIRouter()


@router.post("/{publication_id}", response_model=ConflictCheckResponse)
async def check_conflicts_post(
    publication_id: int,
    request: ConflictCheckRequest,
    redis_client: redis.Redis | None = Depends(get_redis_client),
    reviewer_service: ReviewerService = Depends(get_reviewer_service),
    publication_repository: PublicationRepository = Depends(get_publication_repository),
) -> ConflictCheckResponse:
    """Check conflicts for a publication with multiple applicants (POST)."""
    logger.info(
        "Received conflict check request for publication_id=%d with %d applicants",
        publication_id,
        len(request.applicants),
    )

    cache_key = conflicts_cache_key(publication_id, request.applicants)

    if redis_client:
        cached = await redis_client.get(cache_key)
        if cached:
            logger.info("Cache hit for key: %s", cache_key)
            return ConflictCheckResponse.model_validate_json(cached)  # type: ignore[arg-type]

    try:
        publication, conflict_result = await reviewer_service.check_publication_conflicts_by_id(
            publication_id=publication_id,
            applicants=request.applicants,
            publication_repository=publication_repository,
        )

        response_obj = ConflictCheckResponse(
            publication_id=publication.id,
            doi=publication.doi,
            title=publication.title,
            has_conflicts=conflict_result.has_conflicts,
            conflicts=[ConflictDetail.model_validate(c) for c in conflict_result.conflicts],
        )

        if redis_client:
            await redis_client.setex(cache_key, CACHE_TTL_SECONDS, response_obj.model_dump_json())

        return response_obj

    except PublicationNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        logger.exception("Error checking conflicts: %s", str(e))
        raise HTTPException(status_code=500, detail="Internal server error") from e

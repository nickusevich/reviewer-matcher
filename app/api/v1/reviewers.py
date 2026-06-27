# app/api/v1/reviewers.py
"""API endpoints for reviewer matching."""

import time

import redis.asyncio as redis
from fastapi import APIRouter, Depends, HTTPException

from app.cache.keys import match_reviewers_cache_key
from app.cache.redis import get_redis_client
from app.core.config import settings
from app.core.logging import logger
from app.dependencies import get_publication_repository, get_reviewer_service
from app.repositories.publication_repository import PublicationRepository
from app.schemas import (
    Author,
    MatchReviewersMetadata,
    MatchReviewersRequest,
    MatchReviewersResponse,
    PublicationMatch,
)
from app.services.reviewer_service import ReviewerService

CACHE_TTL_SECONDS = settings.cache_ttl_seconds

router = APIRouter()


@router.post("", response_model=MatchReviewersResponse)
async def match_reviewers(
    request: MatchReviewersRequest,
    redis_client: redis.Redis | None = Depends(get_redis_client),
    reviewer_service: ReviewerService = Depends(get_reviewer_service),
    publication_repository: PublicationRepository = Depends(get_publication_repository),
) -> MatchReviewersResponse:
    """Find publications matching the abstract, filtered for conflicts."""
    start_time = time.time()
    logger.info(
        "Received match_reviewers request: abstract_length=%d, applicants=%d",
        len(request.abstract),
        len(request.applicants),
    )

    cache_key = match_reviewers_cache_key(
        abstract=request.abstract,
        applicants=request.applicants,
        target_count=request.target_count,
    )

    if redis_client:
        cached = await redis_client.get(cache_key)
        if cached:
            logger.info("Cache hit for key: %s", cache_key)
            return MatchReviewersResponse.model_validate_json(cached)  # type: ignore[arg-type]

    try:
        result = await reviewer_service.match_reviewers_with_backfill(
            abstract=request.abstract,
            applicants=request.applicants,
            target_count=request.target_count,
            publication_repository=publication_repository,
        )

        matches = [
            PublicationMatch(
                publication_id=scored.publication.id,
                doi=scored.publication.doi,
                title=scored.publication.title,
                abstract=scored.publication.abstract,
                publication_year=scored.publication.publication_year,
                similarity_score=scored.similarity_score,
                authors=[Author.model_validate(a) for a in scored.publication.authors],
            )
            for scored in result.matches
        ]

        query_time_ms = int((time.time() - start_time) * 1000)

        response_obj = MatchReviewersResponse(
            matches=matches,
            metadata=MatchReviewersMetadata(
                total_results=len(matches),
                conflicts_filtered=result.conflicts_filtered,
                query_time_ms=query_time_ms,
            ),
        )

        if redis_client:
            await redis_client.setex(cache_key, CACHE_TTL_SECONDS, response_obj.model_dump_json())

        return response_obj

    except Exception as e:
        logger.exception("Error matching reviewers: %s", str(e))
        raise HTTPException(status_code=500, detail="Internal server error") from e

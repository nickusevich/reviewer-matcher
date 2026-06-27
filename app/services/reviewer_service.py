# app/services/reviewer_service.py
"""Service for matching reviewers to research abstracts."""

from app.core.config import settings
from app.core.exceptions import PublicationNotFoundError
from app.core.logging import logger
from app.models import ConflictCheckResult, MatchResult, Publication, ScoredPublication
from app.repositories.publication_repository import PublicationRepository
from app.schemas import Applicant
from app.services.conflict_service import ConflictService
from app.services.embedding_service import EmbeddingService


class ReviewerService:
    """Service for finding suitable reviewers for research grants."""

    def __init__(
        self,
        conflict_service: ConflictService,
        embedding_service: EmbeddingService,
    ):
        self._conflict_service = conflict_service
        self._embedding_service = embedding_service
        logger.info("ReviewerService initialized")

    async def check_publication_conflicts_by_id(
        self,
        publication_id: int,
        applicants: list[Applicant],
        publication_repository: PublicationRepository,
    ) -> tuple[Publication, ConflictCheckResult]:
        """Check a specific publication for conflicts with given applicants."""
        publication = await publication_repository.get_by_id(publication_id)

        if not publication:
            raise PublicationNotFoundError(publication_id)

        conflict_result = self._conflict_service.check_publication_conflicts(
            publication, applicants
        )
        return publication, conflict_result

    async def match_reviewers_with_backfill(
        self,
        abstract: str,
        applicants: list[Applicant],
        target_count: int,
        publication_repository: PublicationRepository,
    ) -> MatchResult:
        """Find similar publications and filter out conflicts."""
        embeddings = await self._embedding_service.generate_embeddings_batch([abstract])
        embedding = embeddings[0]

        clean_results: list[ScoredPublication] = []
        offset = 0
        batch_size = settings.default_batch_size
        conflicts_filtered = 0

        for _attempt in range(settings.max_search_iterations):
            candidates = await publication_repository.search_by_similarity(
                query_embedding=embedding, limit=batch_size, offset=offset
            )

            if not candidates:
                break

            for scored_pub in candidates:
                conflict_check = self._conflict_service.check_publication_conflicts(
                    scored_pub.publication, applicants
                )

                if conflict_check.has_conflicts:
                    conflicts_filtered += 1
                else:
                    clean_results.append(scored_pub)

                if len(clean_results) >= target_count:
                    break

            if len(clean_results) >= target_count:
                break

            offset += batch_size

        return MatchResult(
            matches=clean_results[:target_count],
            conflicts_filtered=conflicts_filtered,
        )

# app/repositories/publication_repository.py
"""Repository for publication database operations."""

from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import logger
from app.models import AuthorData, Publication, ScoredPublication


class PublicationRepository:
    """Handles all database operations for publications."""

    def __init__(self, db: AsyncSession):
        self._db = db

    async def get_by_id(self, publication_id: int) -> Publication | None:
        """Fetch a single publication by ID."""
        logger.debug(f"Fetching publication with id={publication_id}")

        try:
            query = text(
                """
                SELECT id, doi, title, abstract, publication_year, authors
                FROM publications
                WHERE id = :publication_id
            """
            )

            result = await self._db.execute(query, {"publication_id": publication_id})
            row = result.fetchone()

            if not row:
                logger.warning(f"Publication with id={publication_id} not found")
                return None

            logger.debug(f"Successfully fetched publication: {row.title}")
            return self._row_to_publication(row)

        except Exception as e:
            logger.error(f"Error fetching publication {publication_id}: {e}", exc_info=True)
            raise

    async def search_by_similarity(
        self, query_embedding: list[float], limit: int = 50, offset: int = 0
    ) -> list[ScoredPublication]:
        """Search publications by embedding similarity using cosine distance."""
        logger.info(f"Searching similar publications with limit={limit}, offset={offset}")
        logger.debug(f"Query embedding dimension: {len(query_embedding)}")

        try:
            embedding_str = "[" + ",".join(map(str, query_embedding)) + "]"

            query = text(
                """
                SELECT
                    id, doi, title, abstract, publication_year, authors,
                    1 - (embedding <=> CAST(:embedding AS vector)) AS similarity_score
                FROM publications
                WHERE embedding IS NOT NULL
                ORDER BY embedding <=> CAST(:embedding AS vector)
                LIMIT :limit
                OFFSET :offset
            """
            )

            result = await self._db.execute(
                query, {"embedding": embedding_str, "limit": limit, "offset": offset}
            )

            publications = [
                ScoredPublication(
                    publication=self._row_to_publication(row),
                    similarity_score=float(row.similarity_score),
                )
                for row in result
            ]

            logger.info(f"Found {len(publications)} similar publications")
            if publications:
                logger.debug(f"Top similarity score: {publications[0].similarity_score:.4f}")

            return publications

        except Exception as e:
            logger.error(f"Error searching similar publications: {e}", exc_info=True)
            raise

    def _row_to_publication(self, row: Any) -> Publication:
        """Convert a database row to a Publication dataclass."""
        return Publication(
            id=row.id,
            doi=row.doi,
            title=row.title,
            abstract=row.abstract,
            publication_year=row.publication_year,
            authors=self._parse_authors(row.authors),
        )

    @staticmethod
    def _parse_authors(raw_authors: list[dict] | None) -> list[AuthorData]:
        """Parse JSON author data into AuthorData dataclasses."""
        if not raw_authors:
            return []
        return [
            AuthorData(
                name=a.get("name", ""),
                orcid=a.get("orcid", ""),
                institution=a.get("institution", ""),
            )
            for a in raw_authors
        ]

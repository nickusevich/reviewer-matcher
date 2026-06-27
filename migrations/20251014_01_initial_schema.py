"""
Initial schema with pgvector support.
"""

from yoyo import step

steps = [
    step(
        # UP
        """
        CREATE EXTENSION IF NOT EXISTS vector;

        CREATE TABLE IF NOT EXISTS publications (
            id BIGSERIAL PRIMARY KEY,
            doi TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            abstract TEXT,
            publication_year INTEGER,
            embedding vector(1536),
            authors JSONB NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        -- doi already has a unique index from the UNIQUE constraint, so no separate one here.
        CREATE INDEX IF NOT EXISTS idx_publications_year ON publications(publication_year);
        CREATE INDEX IF NOT EXISTS idx_publications_authors ON publications USING gin(authors);

        -- Vector index so similarity search is fast: without it, every query scans and ranks
        -- ALL rows. HNSW works on an empty table (IVFFlat must be built after data is loaded),
        -- and "cosine" here must match the <=> (cosine-distance) operator used by the query.
        CREATE INDEX IF NOT EXISTS idx_publications_embedding
            ON publications USING hnsw (embedding vector_cosine_ops);
        """,
        # DOWN
        """
        DROP INDEX IF EXISTS idx_publications_embedding;
        DROP INDEX IF EXISTS idx_publications_authors;
        DROP INDEX IF EXISTS idx_publications_year;
        DROP TABLE IF EXISTS publications;
        DROP EXTENSION IF EXISTS vector;
        """,
    )
]

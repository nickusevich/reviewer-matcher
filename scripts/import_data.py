"""Import OpenAlex publications into database."""

import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import psycopg2
from psycopg2.extras import execute_batch

sys.path.append(str(Path(__file__).parent.parent))

from app.core.config import settings
from app.core.exceptions import EmbeddingServiceError
from app.services.embedding_service import EmbeddingService

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

BATCH_SIZE = 100
# text-embedding-3-small accepts at most 8192 tokens per input. Cap the text well under
# that (~4 chars/token) so a handful of very long abstracts can't 400 the whole batch.
MAX_EMBEDDING_CHARS = 20000
DATA_DIR = Path(__file__).parent.parent / "data"


def reconstruct_abstract(inverted_index: Optional[Dict]) -> str:
    if not inverted_index:
        return ""

    words = [(pos, word) for word, positions in inverted_index.items() for pos in positions]
    words.sort()
    return " ".join(word for _, word in words)


def extract_orcid(orcid: Optional[str]) -> Optional[str]:
    if not orcid:
        return None
    result = (
        orcid.replace("https://orcid.org/", "") if orcid.startswith("https://orcid.org/") else orcid
    )
    return result if result else None


def extract_doi(doi: Optional[str]) -> Optional[str]:
    if not doi:
        return None
    return doi.replace("https://doi.org/", "") if doi.startswith("https://doi.org/") else doi


def extract_institution(institutions: List[Dict]) -> Optional[str]:
    if not institutions:
        return None
    return institutions[0].get("display_name")


def parse_author(authorship: Dict) -> Dict:
    author = authorship.get("author", {})
    return {
        "name": author.get("display_name", ""),
        "orcid": extract_orcid(author.get("orcid")),
        "institution": extract_institution(authorship.get("institutions", [])),
    }


def parse_publication(work: Dict) -> Optional[Dict]:
    doi = extract_doi(work.get("doi"))
    if not doi:
        return None

    title = work.get("title", "").strip()
    if not title:
        return None

    return {
        "doi": doi,
        "title": title,
        "abstract": reconstruct_abstract(work.get("abstract_inverted_index")),
        "publication_year": work.get("publication_year"),
        "authors": [parse_author(auth) for auth in work.get("authorships", [])],
    }


def create_embedding_text(publication: Dict) -> str:
    abstract = publication.get("abstract", "")
    text = f"{publication['title']}. {abstract}" if abstract else publication["title"]
    return text[:MAX_EMBEDDING_CHARS]


def prepare_batch_data(publications: List[Dict], embeddings: List[Any]) -> List[tuple[Any, ...]]:
    return [
        (p["doi"], p["title"], p["abstract"], p["publication_year"], emb, json.dumps(p["authors"]))
        for p, emb in zip(publications, embeddings, strict=False)
    ]


def insert_publications(cursor: Any, publications: List[Dict], embeddings: List[Any]) -> int:
    if not publications:
        return 0

    cursor.execute("SELECT COUNT(*) FROM publications")
    before = cursor.fetchone()[0]

    query = """
        INSERT INTO publications (doi, title, abstract, publication_year, embedding, authors)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (doi) DO NOTHING
    """

    execute_batch(cursor, query, prepare_batch_data(publications, embeddings))

    cursor.execute("SELECT COUNT(*) FROM publications")
    after = cursor.fetchone()[0]

    return int(after - before)


async def process_batch(
    publications: List[Dict], embedding_service: EmbeddingService, cursor: Any, db: Any
) -> int:
    if not publications:
        return 0

    texts = [create_embedding_text(p) for p in publications]

    try:
        embeddings = await embedding_service.generate_embeddings_batch(texts)
    except EmbeddingServiceError as e:
        # One bad record must not drop the whole batch: fall back to embedding each
        # record on its own and skip only the ones the API still rejects.
        logger.warning(f"Batch of {len(publications)} failed ({e}); embedding individually")
        return await embed_individually(publications, embedding_service, cursor, db)

    inserted = insert_publications(cursor, publications, embeddings)
    db.commit()

    return inserted


async def embed_individually(
    publications: List[Dict], embedding_service: EmbeddingService, cursor: Any, db: Any
) -> int:
    inserted = 0
    for pub in publications:
        try:
            embeddings = await embedding_service.generate_embeddings_batch(
                [create_embedding_text(pub)]
            )
            inserted += insert_publications(cursor, [pub], embeddings)
            db.commit()
        except EmbeddingServiceError as e:
            logger.warning(f"Skipping {pub.get('doi')}: {e}")
    return inserted


async def process_file(
    file_path: Path,
    embedding_service: EmbeddingService,
    cursor: Any,
    db: Any,
    existing_dois: set[str],
) -> int:
    if not file_path.exists():
        logger.error(f"File not found: {file_path}")
        return 0

    logger.info(f"Processing {file_path.name}")

    publications: List[Dict] = []
    total_imported = 0

    with open(file_path, "r") as f:
        for line_num, line in enumerate(f, 1):
            try:
                work = json.loads(line)
                pub = parse_publication(work)
            except Exception as e:
                logger.warning(f"Line {line_num}: skipped ({e})")
                continue

            # Skip records already in the DB so re-runs don't re-embed them (saves API cost).
            if not pub or pub["doi"] in existing_dois:
                continue

            publications.append(pub)
            existing_dois.add(pub["doi"])

            if len(publications) >= BATCH_SIZE:
                total_imported += await process_batch(publications, embedding_service, cursor, db)
                publications.clear()

    if publications:
        total_imported += await process_batch(publications, embedding_service, cursor, db)

    return total_imported


def get_publication_files() -> List[Path]:
    return [
        DATA_DIR / "publications_2021.jsonl",
        DATA_DIR / "publications_2022.jsonl",
        DATA_DIR / "publications_2023.jsonl",
        DATA_DIR / "publications_2024.jsonl",
        DATA_DIR / "publications_2025.jsonl",
    ]


def validate_files(files: List[Path]) -> None:
    missing = [f for f in files if not f.exists()]
    if not missing:
        return

    logger.error(f"Missing files: {[str(f) for f in missing]}")
    sys.exit(1)


def initialize_services() -> tuple[EmbeddingService, Any]:
    try:
        embedding_service = EmbeddingService()
        db = psycopg2.connect(settings.database_url)
        return embedding_service, db
    except Exception as e:
        logger.error(f"Initialization failed: {e}")
        sys.exit(1)


async def main() -> None:
    logger.info("Starting publication import")

    files = get_publication_files()
    validate_files(files)

    embedding_service, db = initialize_services()
    cursor = db.cursor()

    try:
        cursor.execute("SELECT doi FROM publications")
        existing_dois = {row[0] for row in cursor.fetchall()}
        logger.info(f"{len(existing_dois)} publications already imported; they will be skipped")

        total_imported = 0
        for f in files:
            total_imported += await process_file(f, embedding_service, cursor, db, existing_dois)
        logger.info(f"Import complete: {total_imported} publications imported")
    finally:
        cursor.close()
        db.close()
        await embedding_service.aclose()


if __name__ == "__main__":
    asyncio.run(main())

# Reviewer Matching System

A backend service that matches research grant applications to potential reviewers from scientific publications. Uses semantic search with vector embeddings and detects conflicts of interest.

Built with FastAPI, PostgreSQL (pgvector), Redis, and OpenRouter API.

## Features

- **Semantic Search** - Matches abstracts to publications using vector embeddings (OpenAI text-embedding-3-small)
- **Conflict Detection** - Identifies co-authorship and institutional conflicts of interest
- **Backfill Algorithm** - Ensures sufficient conflict-free results through iterative search
- **Caching Layer** - Redis caching with graceful degradation
- **REST API** - Clean FastAPI endpoints with OpenAPI documentation

## Architecture
```
app/
├── api/v1/              # HTTP endpoints
│   ├── conflicts.py     # POST /conflicts/{id}
│   └── reviewers.py     # POST /match-reviewers
├── cache/               # Redis caching
├── core/                # Config, logging, exceptions
├── db/                  # Database connection
├── repositories/        # Data access layer
├── services/            # Business logic
│   ├── conflict_service.py
│   ├── embedding_service.py
│   └── reviewer_service.py
├── dependencies.py      # FastAPI dependency injection
├── main.py              # Application entry point
└── schemas.py           # Pydantic models
```

## Quick Start

### Prerequisites

- Docker & Docker Compose
- Python 3.13+
- uv package manager

### Setup
```bash
# 1. Clone repository
git clone https://github.com/your-username/reviewer-matching-system.git
cd reviewer-matching-system

# 2. Configure environment — required BEFORE docker-compose
cp .env.example .env
# Edit .env and set OPENROUTER_API_KEY (get one at https://openrouter.ai/keys)

# 3. Download dataset (~2.6GB)
curl -L "https://www.dropbox.com/scl/fi/70ooetwd44n4jctxfmtwi/publications.zip?rlkey=lub8ugb6vfk4lnv9a6bupz7gs&st=uyqcqfru&e=1&dl=0" -o publications.zip
unzip publications.zip -d data/

# 4. Start the full stack: Postgres + pgvector, Redis, migrations, and the API
docker-compose up -d

# 5. Install Python deps locally (used by the import script)
uv venv
uv pip install -e .

# 6. Import publications (generates embeddings via OpenRouter)
uv run python scripts/import_data.py

# (Optional) For local dev with hot reload, stop the api container and run:
#   uv run uvicorn app.main:app --reload
```

### Verify Installation
```bash
# Health check
curl http://localhost:8000/health

# Expected response:
# {"status":"healthy","version":"1.0.0","database":"connected","embeddings":"loaded"}
```

## API Endpoints

### POST /api/v1/match-reviewers

Find publications matching an abstract, filtered for conflicts.

**Request:**
```json
{
  "abstract": "This study investigates the biodiversity of fungal species...",
  "applicants": [
    {
      "name": "Leho Tedersoo",
      "orcid": "0000-0002-1635-1249",
      "institution": "University of Tartu"
    }
  ],
  "target_count": 20
}
```

**Response:**
```json
{
  "matches": [
    {
      "publication_id": 12345,
      "doi": "10.1038/s41586-024-07487-w",
      "title": "Accurate structure prediction...",
      "similarity_score": 0.8234,
      "authors": [{"name": "John Smith", "orcid": "...", "institution": "..."}],
      "publication_year": 2024
    }
  ],
  "metadata": {
    "total_results": 20,
    "conflicts_filtered": 5,
    "query_time_ms": 847
  }
}
```


### POST /api/v1/conflicts/{publication_id}

Check conflicts for multiple applicants.

**Request:**
```json
{
  "applicants": [
    {"name": "Leho Tedersoo", "orcid": "0000-0002-1635-1249", "institution": "University of Tartu"}
  ]
}
```

**Response:**
```json
{
  "publication_id": 12345,
  "doi": "10.1038/s41588-021-00913-z",
  "title": "Large-scale cis- and trans-eQTL analyses",
  "has_conflicts": true,
  "conflicts": [
    {
      "applicant_orcid": "0000-0002-1635-1249",
      "applicant_name": "Leho Tedersoo",
      "conflict_type": "co-authorship",
      "evidence": {
        "coauthor_name": "Reedik Mägi",
        "coauthor_orcid": "0000-0002-2964-6011",
        "years": [2019, 2020, 2021],
        "publication_count": 5
      }
    }
  ]
}
```

## Implementation Details

### Conflict Detection

Two types of conflicts are detected:

**1. Co-authorship Conflict**
- Checks if applicant co-authored with any publication author since 2019 (configurable via `ConflictService.COAUTHORSHIP_SINCE_YEAR`)
- Data source: `author_history.jsonl` (pre-computed from OpenAlex)
- Returns evidence with collaboration years and publication count

**2. Institutional Conflict**
- Checks if applicant works at the same institution as any publication author
- Handles name variations (e.g., "University of Tartu" = "Tartu Ülikool" = "UT")
- Normalization mappings for Estonian institutions included

### Backfill Algorithm

The matching algorithm ensures `target_count` conflict-free results:
```
1. Generate embedding for input abstract
2. Fetch batch of 50 similar publications (ordered by cosine similarity)
3. Filter out publications with conflicts
4. If results < target_count, fetch next batch
5. Repeat until target_count reached or max 10 iterations
```

### Embedding Generation

- Model: `openai/text-embedding-3-small` via OpenRouter API
- Dimensions: 1536
- Similarity: Cosine distance using pgvector

### Caching Strategy

- Cache key: SHA256 hash of request parameters
- TTL: 1 hour (configurable)
- Graceful degradation: System works when Redis is offline

## Configuration

Environment variables (`.env`):

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection string | Required |
| `OPENROUTER_API_KEY` | OpenRouter API key | Required |
| `EMBEDDING_MODEL` | Embedding model identifier | `openai/text-embedding-3-small` |
| `REDIS_HOST` | Redis host | `reviewer_redis` |
| `REDIS_PORT` | Redis port | `6379` |
| `DEFAULT_BATCH_SIZE` | Publications per search iteration | `50` |
| `MAX_SEARCH_ITERATIONS` | Maximum backfill iterations | `10` |
| `CACHE_TTL_SECONDS` | Cache time-to-live | `3600` |
| `LOG_LEVEL` | Log verbosity (DEBUG, INFO, WARNING, ERROR) | `INFO` |

## Testing

### Run Tests
```bash
# Install dev dependencies
uv pip install -e ".[dev]"

# Run all tests
uv run pytest

# Run with coverage
uv run pytest --cov=app tests/
```

### Validate Conflict Detection

Test against ground truth data (172 verified conflicts):
```bash
uv run python scripts/validate_ground_truth.py
```

Output:
```
VALIDATION RESULTS
============================================================
Total ground truth conflicts: 172
True positives (detected):    149
False negatives (missed):     23
Recall:                       86.6%

MISSED BY TYPE
  institutional: 23
```

**Breakdown (172 conflicts span 23 publications):**
- **Co-authorship — 20 / 20 (100%):** every co-authorship conflict is detected from the
  pre-computed `author_history.jsonl` network.
- **Institutional — 149 / 172 (86.6%):** the 23 misses are publications where no author's
  *primary* affiliation matches the applicant's institution. `extract_institution()` in
  `scripts/import_data.py` stores only the first affiliation per author, so conflicts that
  hinge on a secondary OpenAlex affiliation are not detected. Importing all affiliations per
  author is the planned fix to close this gap.

## Dataset

The system uses ~111,000 OpenAlex publication records:

| Year | Publications | Description |
|------|--------------|-------------|
| 2021 | 1,000 | Minimal subset for quick validation |
| 2022 | 10,000 | Development subset |
| 2023 | 40,000 | Medium testing subset |
| 2024 | 40,000 | Large subset |
| 2025 | 20,000 | Full dataset |

For faster development, import a subset by trimming `get_publication_files()`:
```python
# In scripts/import_data.py
def get_publication_files() -> List[Path]:
    return [
        DATA_DIR / "publications_2021.jsonl",
        DATA_DIR / "publications_2022.jsonl",
    ]
```

## Project Structure
```
.
├── app/                    # Application code
├── data/                   # Dataset files
│   ├── publications_*.jsonl
│   ├── author_history.jsonl
│   ├── test_applicants.jsonl
│   └── ground_truth_conflicts.json
├── migrations/             # Database migrations
├── scripts/                # Utility scripts
│   ├── import_data.py
│   └── validate_ground_truth.py
├── tests/                  # Test suite
├── docker-compose.yml
├── pyproject.toml
└── README.md
```

## API Documentation

Interactive API docs available at:
- http://localhost:8000/docs

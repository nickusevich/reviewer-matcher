# app/schemas.py
"""Pydantic schemas for API requests and responses."""

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Common Models


class Author(BaseModel):
    """Publication author information."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    orcid: str | None = None
    institution: str | None = None

    @field_validator("orcid", "institution", mode="before")
    @classmethod
    def empty_str_to_none(cls, v: str | None) -> str | None:
        return v or None


class Applicant(BaseModel):
    """Grant applicant information."""

    name: str
    orcid: str | None = None
    institution: str


# Health Check


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    version: str
    database: str
    embeddings: str


# Match Reviewers


class MatchReviewersRequest(BaseModel):
    """Request body for POST /api/v1/match-reviewers."""

    abstract: str = Field(
        ...,
        min_length=5,
        max_length=1000,
        description="Research abstract to match against publications",
    )
    applicants: list[Applicant] = Field(
        ...,
        min_length=1,
        description="List of grant applicants to check for conflicts",
    )
    target_count: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Number of conflict-free results to return",
    )


class PublicationMatch(BaseModel):
    """A matched publication in the response."""

    publication_id: int
    doi: str
    title: str
    abstract: str | None = None
    publication_year: int | None = None
    similarity_score: float
    authors: list[Author]


class MatchReviewersMetadata(BaseModel):
    """Metadata about the matching operation."""

    total_results: int
    conflicts_filtered: int
    query_time_ms: int


class MatchReviewersResponse(BaseModel):
    """Response body for POST /api/v1/match-reviewers."""

    matches: list[PublicationMatch]
    metadata: MatchReviewersMetadata


# Conflict Check


class ConflictCheckRequest(BaseModel):
    """Request body for POST /api/v1/conflicts/{publication_id}."""

    applicants: list[Applicant] = Field(
        ...,
        min_length=1,
        description="List of applicants to check for conflicts",
    )


class CoauthorshipEvidence(BaseModel):
    """Evidence for a co-authorship conflict."""

    model_config = ConfigDict(from_attributes=True)

    coauthor_name: str
    coauthor_orcid: str
    years: list[int]
    publication_count: int


class InstitutionalEvidence(BaseModel):
    """Evidence for an institutional conflict."""

    model_config = ConfigDict(from_attributes=True)

    shared_institution: str
    publication_author: str
    publication_author_orcid: str | None = None

    @field_validator("publication_author_orcid", mode="before")
    @classmethod
    def empty_str_to_none(cls, v: str | None) -> str | None:
        return v or None


class ConflictDetail(BaseModel):
    """Details about a detected conflict."""

    model_config = ConfigDict(from_attributes=True)

    applicant_orcid: str
    applicant_name: str
    conflict_type: str
    evidence: CoauthorshipEvidence | InstitutionalEvidence


class ConflictCheckResponse(BaseModel):
    """Response body for conflict check endpoints."""

    model_config = ConfigDict(from_attributes=True)

    publication_id: int
    doi: str
    title: str
    has_conflicts: bool
    conflicts: list[ConflictDetail]

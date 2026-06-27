# app/models.py
"""Domain dataclasses for internal data transfer between layers."""

from dataclasses import dataclass, field


@dataclass
class AuthorData:
    """Author record from the publications DB."""

    name: str
    orcid: str = ""
    institution: str = ""


@dataclass
class Publication:
    """Publication record returned by the repository layer."""

    id: int
    doi: str
    title: str
    publication_year: int
    authors: list[AuthorData]
    abstract: str | None = None


@dataclass
class ScoredPublication:
    """A Publication paired with search metadata."""

    publication: Publication
    similarity_score: float


@dataclass
class CoauthorshipEvidence:
    coauthor_name: str
    coauthor_orcid: str
    years: list[int]
    publication_count: int


@dataclass
class InstitutionalEvidence:
    shared_institution: str
    publication_author: str
    publication_author_orcid: str | None = None


@dataclass
class ConflictDetail:
    applicant_orcid: str
    applicant_name: str
    conflict_type: str
    evidence: CoauthorshipEvidence | InstitutionalEvidence


@dataclass
class ConflictCheckResult:
    has_conflicts: bool
    conflicts: list[ConflictDetail] = field(default_factory=list)


@dataclass
class MatchResult:
    matches: list[ScoredPublication]
    conflicts_filtered: int

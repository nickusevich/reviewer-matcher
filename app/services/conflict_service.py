# app/services/conflict_service.py
"""Service for detecting conflicts of interest."""

import json
from dataclasses import dataclass, field

from app.core.exceptions import AuthorHistoryLoadError, ConflictDetectionError
from app.core.logging import logger
from app.models import (
    AuthorData,
    CoauthorshipEvidence,
    ConflictCheckResult,
    ConflictDetail,
    InstitutionalEvidence,
    Publication,
)
from app.schemas import Applicant


@dataclass
class CoauthorInfo:
    """Stores detailed co-authorship relationship data."""

    orcid: str
    name: str
    years: list[int] = field(default_factory=list)
    publication_count: int = 0


class ConflictService:
    """Detects conflicts of interest between publication authors and grant applicants."""

    # Co-authorships before this year are ignored when building the network.
    COAUTHORSHIP_SINCE_YEAR = 2019

    INSTITUTION_MAPPINGS = {
        "university of tartu": [
            "university of tartu",
            "tartu ülikool",
            "tartu university",
            "tartu ülikool, estonia",
            "ut",
        ],
        "tallinn university of technology": [
            "tallinn university of technology",
            "taltech",
            "ttu",
            "tallinna tehnikaülikool",
        ],
        "estonian university of life sciences": [
            "estonian university of life sciences",
            "eesti maaülikool",
            "emü",
        ],
        "university of chinese academy of sciences": [
            "university of chinese academy of sciences",
            "ucas",
            "chinese academy of sciences",
            "cas",
        ],
    }

    def __init__(self, author_history_path: str = "data/author_history.jsonl"):
        """Load the co-authorship history data once at startup."""
        logger.info(f"Initializing ConflictService with data from: {author_history_path}")

        self._canonical_by_alias: dict[str, str] = {
            alias: canonical
            for canonical, variations in self.INSTITUTION_MAPPINGS.items()
            for alias in variations
        }

        self.coauthor_network: dict[str, dict[str, CoauthorInfo]] = {}
        self._load_author_history(author_history_path)

    def _load_author_history(self, path: str) -> None:
        """Load author_history.jsonl into memory for fast lookups."""
        try:
            with open(path, "r", encoding="utf-8") as f:
                total_records = 0
                filtered_records = 0

                for line in f:
                    record = json.loads(line)
                    author_orcid = record["author_orcid"]
                    year = record["year"]
                    total_records += 1

                    if year < self.COAUTHORSHIP_SINCE_YEAR:
                        filtered_records += 1
                        continue

                    if author_orcid not in self.coauthor_network:
                        self.coauthor_network[author_orcid] = {}

                    for coauthor in record["coauthors"]:
                        coauthor_orcid = coauthor["orcid"]
                        coauthor_name = coauthor.get("name", "")

                        self._add_coauthor_relationship(
                            author_orcid, coauthor_orcid, coauthor_name, year
                        )

                        self._add_coauthor_relationship(coauthor_orcid, author_orcid, "", year)

            logger.info(f"Loaded co-authorship data for {len(self.coauthor_network)} authors")
            logger.info(
                f"Processed {total_records} records, filtered {filtered_records} (pre-2019)"
            )

        except FileNotFoundError as e:
            raise AuthorHistoryLoadError(path, "File not found") from e
        except json.JSONDecodeError as e:
            raise AuthorHistoryLoadError(path, f"Invalid JSON: {e}") from e

    def _add_coauthor_relationship(
        self, author_orcid: str, coauthor_orcid: str, coauthor_name: str, year: int
    ) -> None:
        """Add or update a co-authorship relationship."""
        if author_orcid not in self.coauthor_network:
            self.coauthor_network[author_orcid] = {}

        if coauthor_orcid not in self.coauthor_network[author_orcid]:
            self.coauthor_network[author_orcid][coauthor_orcid] = CoauthorInfo(
                orcid=coauthor_orcid, name=coauthor_name, years=[], publication_count=0
            )

        info = self.coauthor_network[author_orcid][coauthor_orcid]

        if year not in info.years:
            info.years.append(year)

        info.publication_count += 1

        if coauthor_name and not info.name:
            info.name = coauthor_name

    def _normalize_institution(self, institution: str) -> str:
        """Normalize institution names for comparison."""
        if not institution:
            return ""

        inst = institution.lower().strip()

        for part in inst.split(","):
            canonical = self._canonical_by_alias.get(part.strip())
            if canonical:
                return canonical

        return inst

    def check_coauthorship_conflict(
        self, pub_author: AuthorData, applicant_orcid: str
    ) -> CoauthorshipEvidence | None:
        """Check if a publication author and an applicant have co-authored together."""
        if not pub_author.orcid or not applicant_orcid:
            return None

        author_coauthors = self.coauthor_network.get(pub_author.orcid, {})

        if applicant_orcid in author_coauthors:
            info = author_coauthors[applicant_orcid]
            logger.info(f"Co-authorship conflict: {pub_author.orcid} <-> {applicant_orcid}")
            return CoauthorshipEvidence(
                coauthor_name=pub_author.name,
                coauthor_orcid=pub_author.orcid,
                years=sorted(info.years),
                publication_count=info.publication_count,
            )

        return None

    def check_institutional_conflict(self, pub_author_inst: str, applicant_inst: str) -> bool:
        """Check if publication author and applicant work at the same institution."""
        if not pub_author_inst or not applicant_inst:
            return False

        norm_pub = self._normalize_institution(pub_author_inst)
        norm_app = self._normalize_institution(applicant_inst)

        has_conflict = norm_pub == norm_app and norm_pub != ""

        if has_conflict:
            logger.info(f"Institutional conflict: '{pub_author_inst}' == '{applicant_inst}'")

        return has_conflict

    def check_publication_conflicts(
        self, publication: Publication, applicants: list[Applicant]
    ) -> ConflictCheckResult:
        """Check if a publication has conflicts with any applicants."""
        try:
            logger.debug(f"Checking conflicts for publication: {publication.doi}")

            conflicts: list[ConflictDetail] = []

            for pub_author in publication.authors:
                for applicant in applicants:
                    app_orcid = applicant.orcid or ""

                    coauth_evidence = self.check_coauthorship_conflict(pub_author, app_orcid)
                    if coauth_evidence:
                        conflicts.append(
                            ConflictDetail(
                                applicant_orcid=app_orcid,
                                applicant_name=applicant.name,
                                conflict_type="co-authorship",
                                evidence=coauth_evidence,
                            )
                        )

                    if self.check_institutional_conflict(
                        pub_author.institution, applicant.institution
                    ):
                        conflicts.append(
                            ConflictDetail(
                                applicant_orcid=app_orcid,
                                applicant_name=applicant.name,
                                conflict_type="institutional",
                                evidence=InstitutionalEvidence(
                                    shared_institution=applicant.institution,
                                    publication_author=pub_author.name,
                                    publication_author_orcid=pub_author.orcid,
                                ),
                            )
                        )

            if conflicts:
                logger.info(f"Publication {publication.doi} has {len(conflicts)} conflict(s)")

            return ConflictCheckResult(has_conflicts=len(conflicts) > 0, conflicts=conflicts)

        except Exception as e:
            logger.error(f"Conflict detection failed: {e}")
            raise ConflictDetectionError(f"Failed to check conflicts: {e}") from e

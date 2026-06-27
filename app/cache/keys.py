# app/cache/keys.py
"""Cache key generation utilities."""

import hashlib
import json

from app.schemas import Applicant


def conflicts_cache_key(publication_id: int, applicants: list[Applicant]) -> str:
    applicant_dicts = [a.model_dump() for a in applicants]
    normalized = sorted(applicant_dicts, key=lambda a: (a.get("orcid") or "", a.get("name") or ""))

    raw = json.dumps({"publication_id": publication_id, "applicants": normalized}, sort_keys=True)

    digest = hashlib.sha256(raw.encode()).hexdigest()
    return f"conflicts:{publication_id}:{digest}"


def match_reviewers_cache_key(abstract: str, applicants: list[Applicant], target_count: int) -> str:
    applicant_dicts = [a.model_dump() for a in applicants]
    normalized_applicants = sorted(
        applicant_dicts, key=lambda a: (a.get("orcid") or "", a.get("name") or "")
    )

    raw = json.dumps(
        {"abstract": abstract, "applicants": normalized_applicants, "target_count": target_count},
        sort_keys=True,
    )

    digest = hashlib.sha256(raw.encode()).hexdigest()
    return f"match_reviewers:{digest}"

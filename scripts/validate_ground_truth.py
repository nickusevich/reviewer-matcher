# scripts/validate_ground_truth.py
"""Validate conflict detection against ground truth data."""

import asyncio
import json
from collections import defaultdict

from sqlalchemy import text

from app.db.connection import get_db
from app.models import Publication
from app.repositories.publication_repository import PublicationRepository
from app.schemas import Applicant
from app.services.conflict_service import ConflictService


async def main() -> None:
    print("Loading ConflictService...")
    detector = ConflictService()

    print("Loading ground truth...")
    try:
        with open("data/ground_truth_conflicts.json", "r") as f:
            ground_truth = json.load(f)["conflicts"]
        print(f"Loaded {len(ground_truth)} ground truth conflicts")
    except FileNotFoundError:
        print("Error: data/ground_truth_conflicts.json not found")
        return

    # Metrics
    true_positives = 0
    false_negatives = 0
    missed_by_type = defaultdict(list)
    results = []

    async with get_db() as db:
        for idx, gt in enumerate(ground_truth, 1):
            clean_doi = gt["publication_doi"].replace("https://doi.org/", "")
            query = text("SELECT id, doi, title, authors FROM publications WHERE doi = :doi")
            row_result = await db.execute(query, {"doi": clean_doi})
            pub = row_result.fetchone()

            if not pub:
                print(f"[{idx}] Publication not found: {clean_doi}")
                missed_by_type["publication_not_found"].append(gt)
                false_negatives += 1
                continue

            applicant = Applicant(
                name=gt["applicant_name"],
                orcid=gt["applicant_orcid"],
                institution=gt["evidence"].get("shared_institution", ""),
            )

            publication = Publication(
                id=pub.id,
                doi=pub.doi,
                title=pub.title,
                publication_year=0,
                authors=PublicationRepository._parse_authors(pub.authors),
            )
            check_result = detector.check_publication_conflicts(publication, [applicant])

            detected_types = [c.conflict_type for c in check_result.conflicts]
            expected_types = gt["conflict_types"]

            detected_any = any(t in detected_types for t in expected_types)

            if detected_any:
                true_positives += 1
                results.append(
                    {
                        "status": "DETECTED",
                        "applicant": gt["applicant_name"],
                        "doi": clean_doi,
                        "expected": expected_types,
                        "detected": detected_types,
                    }
                )
            else:
                false_negatives += 1
                results.append(
                    {
                        "status": "MISSED",
                        "applicant": gt["applicant_name"],
                        "doi": clean_doi,
                        "expected": expected_types,
                        "detected": detected_types,
                    }
                )
                for t in expected_types:
                    missed_by_type[t].append(
                        {
                            "applicant": gt["applicant_name"],
                            "doi": clean_doi,
                        }
                    )

    total = len(ground_truth)
    recall = (true_positives / total * 100) if total > 0 else 0

    print("\n" + "=" * 60)
    print("VALIDATION RESULTS")
    print("=" * 60)
    print(f"Total ground truth conflicts: {total}")
    print(f"True positives (detected):    {true_positives}")
    print(f"False negatives (missed):     {false_negatives}")
    print(f"Recall:                       {recall:.1f}%")

    print("\n" + "-" * 60)
    print("MISSED BY TYPE")
    print("-" * 60)
    for conflict_type, missed_list in missed_by_type.items():
        print(f"  {conflict_type}: {len(missed_list)}")

    print("\n" + "-" * 60)
    print("MISSED CONFLICTS (first 10)")
    print("-" * 60)
    missed = [r for r in results if r["status"] == "MISSED"]
    for r in missed[:10]:
        print(f"  {r['applicant']} | {r['doi'][:30]}... | expected: {r['expected']}")

    report = {
        "summary": {
            "total": total,
            "detected": true_positives,
            "missed": false_negatives,
            "recall_percent": round(recall, 1),
        },
        "missed_by_type": {k: len(v) for k, v in missed_by_type.items()},
        "details": results,
    }

    with open("conflict_validation_report.json", "w") as f:
        json.dump(report, f, indent=2)

    print("\nReport saved to: conflict_validation_report.json")


if __name__ == "__main__":
    asyncio.run(main())

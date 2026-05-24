"""Smoke test for Milestone 1: Dynamic Source Trust Score & Versioning."""

from __future__ import annotations

import sys
from pathlib import Path

from m3.loader import load_kg
from m3.reputation import SourceEvaluator
from m3.schema import Source, SourceMetrics, WeightedPropertyAssertion


def main() -> int:
    project_root = Path(__file__).resolve().parent.parent
    failures: list[str] = []

    def expect(label: str, cond: bool, reason: str) -> None:
        mark = "PASS" if cond else "FAIL"
        print(f"  [{mark}] {label}: {reason}")
        if not cond:
            failures.append(f"{label}: {reason}")

    print("=" * 72)
    print("M3 MILESTONE 1 -- REPUTATION ENGINE & VERSIONING SMOKE TEST")
    print("=" * 72)
    print()

    # ------------------------------------------------------------------
    # 1. Load KG and verify sources are populated
    # ------------------------------------------------------------------
    print("1. Loading KG with sources...")
    try:
        kg = load_kg(project_root)
        expect(
            "Load KG",
            bool(kg.sources),
            f"Successfully loaded {len(kg.sources)} sources from YAML."
        )
        expected_ids = {
            "source_wikipedia",
            "source_britannica",
            "source_ornithology_handbook",
            "source_monotreme_research",
            "source_chiroptera_basics"
        }
        loaded_ids = set(kg.sources.keys())
        expect(
            "Source IDs match",
            expected_ids.issubset(loaded_ids),
            f"Expected sources subset {expected_ids}, got {loaded_ids}."
        )
    except Exception as e:
        expect("Load KG", False, f"Loading KG failed with error: {e}")

    # ------------------------------------------------------------------
    # 2. Test SourceEvaluator Calculations
    # ------------------------------------------------------------------
    print("\n2. Testing SourceEvaluator STS Calculations...")
    evaluator = SourceEvaluator()

    # Academic paper with high metrics
    paper_high = Source(
        id="src_nature_high",
        type="academic_paper",
        title="High citation nature paper",
        authors=["Author A"],
        publish_date="2020-01-01",
        retrieved_date="2026-05-24",
        metrics=SourceMetrics(citations=1000, impact_factor=15.0, peer_reviewed=True)
    )
    sts_high = evaluator.calculate_sts(paper_high)
    expect(
        "Nature Paper Score",
        0.8 <= sts_high <= 1.0,
        f"Nature paper score should be high, got {sts_high}."
    )

    # Social media post
    social_low = Source(
        id="src_twitter_low",
        type="social_media",
        title="Random tweet",
        authors=["UserX"],
        publish_date="2026-05-20",
        retrieved_date="2026-05-24",
        metrics=SourceMetrics(citations=0, peer_reviewed=False)
    )
    sts_social = evaluator.calculate_sts(social_low)
    expect(
        "Social Media Score",
        0.01 <= sts_social < 0.3,
        f"Social media score should be very low, got {sts_social}."
    )

    # Validate that higher quality/citation source scores higher than lower
    expect(
        "STS Comparison",
        sts_high > sts_social,
        f"Nature paper STS ({sts_high}) is greater than tweet STS ({sts_social})."
    )

    # Robustness to invalid date
    bad_date_src = Source(
        id="src_bad_date",
        type="manual",
        title="Doc with weird date",
        authors=["Unknown"],
        publish_date="Not A Date At All",
        retrieved_date="2026-05-24"
    )
    try:
        sts_bad_date = evaluator.calculate_sts(bad_date_src)
        expect(
            "Bad date robustness",
            0.0 <= sts_bad_date <= 1.0,
            f"Successfully computed STS for invalid date: {sts_bad_date}."
        )
    except Exception as e:
        expect("Bad date robustness", False, f"Failed with exception on invalid date: {e}")

    # Robustness to raw year string
    year_only_src = Source(
        id="src_year_only",
        type="manual",
        title="Doc with year only",
        authors=["Unknown"],
        publish_date="2018",
        retrieved_date="2026-05-24"
    )
    try:
        sts_year_only = evaluator.calculate_sts(year_only_src)
        expect(
            "Year only parsing",
            0.0 <= sts_year_only <= 1.0,
            f"Successfully computed STS for year-only publish_date: {sts_year_only}."
        )
    except Exception as e:
        expect("Year only parsing", False, f"Failed with exception on year-only date: {e}")

    # ------------------------------------------------------------------
    # 3. Test Reference Validation
    # ------------------------------------------------------------------
    print("\n3. Testing KG reference validation for weighted properties...")
    
    # Check that current KG validates correctly (it should have no errors)
    errors = kg.validate_references()
    expect(
        "KG Baseline validation",
        len(errors) == 0,
        f"Baseline loaded KG has no validation errors. Errors: {errors}."
    )

    # Let's add a valid WeightedPropertyAssertion to pingu
    pingu = kg.entities["pingu"]
    valid_weighted = WeightedPropertyAssertion(
        property="swims",
        value=True,
        source_ref="source_wikipedia",
        source_version="1.0.0"
    )
    pingu.hasProperty.append(valid_weighted)
    errors_after_valid = kg.validate_references()
    expect(
        "KG validation with valid source",
        len(errors_after_valid) == 0,
        f"KG remains valid with correct source reference. Errors: {errors_after_valid}."
    )

    # Let's add an invalid WeightedPropertyAssertion referencing a nonexistent source
    invalid_weighted = WeightedPropertyAssertion(
        property="swims",
        value=True,
        source_ref="nonexistent_source_id_123",
        source_version="1.0.0"
    )
    pingu.hasProperty.append(invalid_weighted)
    errors_after_invalid = kg.validate_references()
    expect(
        "KG validation catches unknown source",
        len(errors_after_invalid) > 0 and any("nonexistent_source_id_123" in err for err in errors_after_invalid),
        f"KG validation caught unknown source reference. Reported errors: {errors_after_invalid}."
    )

    # Clean up the invalid assertion so we don't leave side-effects
    pingu.hasProperty.pop()
    pingu.hasProperty.pop()

    print()
    print("=" * 72)
    if failures:
        print(f"MILESTONE 1 SMOKE TEST FAILED ({len(failures)} failure(s)):")
        for f in failures:
            print(f"  - {f}")
        return 1
    
    print("MILESTONE 1 SMOKE TEST PASSED.")
    print("All reputation math, schemas, parsing, and reference validations are working.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

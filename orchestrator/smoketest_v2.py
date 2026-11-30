"""Offline smoke test: legacy research may stage hints but never writes the KG."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from m3.build_asp import get_assertion_weight
from m3.loader import load_kg
from m3.reputation import SourceEvaluator
from m3.tools import query
from orchestrator.agent import InvestigativeAgent


def main() -> int:
    project_root = Path(__file__).resolve().parent.parent
    kg = load_kg(project_root)
    failures: list[str] = []

    def expect(label: str, condition: bool) -> None:
        print(f"  [{'PASS' if condition else 'FAIL'}] {label}")
        if not condition:
            failures.append(label)

    print("LOGOS -- SAFE LEGACY RESEARCH SMOKE TEST")
    pingu = kg.entities["pingu"]
    if pingu.hasProperty:
        baseline_score = get_assertion_weight(pingu.hasProperty[0], kg)
    else:
        pingu_assertion = next(
            item for item in kg.assertions if item.subject == "pingu" and item.predicate == "swims"
        )
        evidence_by_id = {item.id: item for item in kg.evidence}
        baseline_score = int(
            max(
                SourceEvaluator().calculate_sts(kg.sources[evidence_by_id[eid].work_id])
                for eid in pingu_assertion.evidence_ids
                if eid in evidence_by_id and evidence_by_id[eid].work_id in kg.sources
            )
            * 100
        )
    expect("baseline assertion score", baseline_score == 61)
    expect("baseline symbolic query", query("has_swims", "pingu").get("holds") is True)

    old_key = os.environ.pop("SERPER_API_KEY", None)
    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = InvestigativeAgent(project_root=root).investigate(
                "dracula", "flight_ability", "offline smoke"
            )
            expect("no credentials means no research or promotion", result is False)
            expect(
                "no active KG writes",
                not (root / "facts").exists() and not (root / "ontology").exists(),
            )
    finally:
        if old_key is not None:
            os.environ["SERPER_API_KEY"] = old_key

    if failures:
        print("FAILED: " + ", ".join(failures))
        return 1
    print("Passed; legacy investigation cannot publish knowledge.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

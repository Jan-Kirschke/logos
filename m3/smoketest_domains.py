"""KG integrity + ASP round-trip smoke across all domains.

Checks that (1) the merged KG (core + datasets/) has no dangling references,
(2) the ASP materializer is deterministic and encodes the new defeasible
rules, and (3) Clingo derives the right verdicts for representative
exception/default pairs in every domain.

Run as:  uv run python -m m3.smoketest_domains
"""

from __future__ import annotations

import sys
from pathlib import Path

from . import tools
from .build import build
from .build_asp import materialize_asp
from .loader import load_kg

# (predicate, entity, expected truth_status, note)
INFERENCE_INVARIANTS = [
    ("has_wheels", "pinta", "unknown", "sailboat blocks the wheels default"),
    ("has_wheels", "cessna", "confirmed", "airplane keeps its wheels (default fires)"),
    ("has_wheels", "maglev", "unknown", "maglev blocks the wheels default"),
    ("burns_fuel", "model_s", "unknown", "electric exception blocks the default"),
    ("burns_fuel", "corolla", "confirmed", "petrol car (default fires)"),
    ("solid_at_room_temp", "mercury", "unknown", "liquid exception blocks the default"),
    ("solid_at_room_temp", "iron", "confirmed", "iron solid (default fires)"),
    ("insulates_electricity", "carbon", "unknown", "graphite exception blocks the default"),
    ("insulates_electricity", "sulfur", "confirmed", "sulfur insulates (default fires)"),
    ("oviparous", "boa_constrictor", "unknown", "viviparous snake blocks the default"),
    ("oviparous", "ball_python", "confirmed", "egg-laying snake (default fires)"),
    ("breathes_water", "african_lungfish", "unknown", "air-breather exception blocks the default"),
    ("breathes_water", "great_white", "confirmed", "shark (default fires)"),
    ("can_fly", "fire_ant", "unknown", "wingless ant blocks the default"),
    ("can_fly", "honeybee", "confirmed", "bee (default fires)"),
    ("can_fly", "emu_bird", "unknown", "flightless bird blocks the default"),
    ("can_fly", "peregrine", "confirmed", "falcon (default fires)"),
]


def main() -> int:
    project_root = Path(__file__).resolve().parent.parent
    print("=" * 72)
    print("KG INTEGRITY + ASP ROUND-TRIP -- all domains")
    print("=" * 72)

    failures: list[str] = []

    def expect(label: str, cond: bool, reason: str) -> None:
        mark = "PASS" if cond else "FAIL"
        print(f"  [{mark}] {label}: {reason}")
        if not cond:
            failures.append(f"{label}: {reason}")

    # 1. Load + reference validation (load_kg raises on dangling refs).
    kg = load_kg(project_root)
    errors = kg.validate_references()
    expect("validate_references", not errors, f"{len(errors)} dangling reference(s)")
    expect(
        "domain coverage",
        {"vehicle", "substance", "reptile", "fish", "insect"} <= set(kg.concepts),
        "vehicles + materials + biology concepts merged into the KG",
    )

    # 2. ASP determinism + content.
    asp_a = materialize_asp(kg)
    asp_b = materialize_asp(kg)
    expect("asp determinism", asp_a == asp_b, "materialize_asp is byte-stable")
    expect(
        "asp encodes new rules",
        all(tok in asp_a for tok in ("not ab_wheels", "not ab_burns_fuel", "not ab_oviparous")),
        "new defeasible defaults present in the generated program",
    )

    # 3. Rebuild artifacts if stale, then run Clingo inference invariants.
    if not (project_root / "build" / "program.lp").exists():
        build(project_root, skip_vectors=True)
    tools._kg.cache_clear()
    tools._kuzu_conn.cache_clear()

    for pred, ent, expected_status, note in INFERENCE_INVARIANTS:
        res = tools.query(pred, entity=ent)
        got = res.get("truth_status")
        expect(
            f"{pred}({ent})",
            got == expected_status and (got in {"confirmed", "refuted"} or res.get("holds") is None),
            f"expected {expected_status}, got {got} (holds={res.get('holds')}) -- {note}",
        )

    print()
    print("=" * 72)
    passed = len(INFERENCE_INVARIANTS) + 4 - len(failures)
    total = len(INFERENCE_INVARIANTS) + 4
    print(f"KG INTEGRITY VERDICT: {passed}/{total} checks passed")
    if failures:
        for f in failures:
            print(f"  - {f}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

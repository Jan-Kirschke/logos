"""Round-trip verification: YAML -> materialized ASP -> Clingo -> spike invariants.

If this passes, it proves that the YAML representation captures the same
defeasible-logic content as the hand-written spike. That's our guarantee
that we haven't lost semantics in the YAML -> ASP translation.

The verification also doubles as a KuzuDB sanity check: a couple of
Cypher queries confirm that the graph is queryable and returns the
expected subclass/exception structure.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import clingo
import kuzu

from .build import build


@dataclass
class Check:
    entity: str
    predicate: str
    expected: bool
    reason: str


SPIKE_INVARIANTS: list[Check] = [
    Check("tweety",       "can_fly",    True,  "sparrow, no ab_fly -> default fires"),
    Check("eddie",        "can_fly",    True,  "eagle, no ab_fly -> default fires"),
    Check("rocky",        "can_fly",    True,  "robin, no ab_fly -> default fires"),
    Check("mystery_bird", "can_fly",    True,  "bird/1 only, no ab_fly -> default fires"),
    Check("pingu",        "can_fly",    False, "penguin AND ab_fly -> default BLOCKED"),
    Check("strauss",      "can_fly",    False, "ostrich AND ab_fly -> default BLOCKED"),
    Check("kira",         "can_fly",    False, "kiwi AND ab_fly -> default BLOCKED"),
    Check("rex",          "can_fly",    False, "dog: not a bird, no can_fly rule applies"),
    Check("perry",        "live_birth", False, "platypus AND ab_live_birth -> default BLOCKED"),
    Check("rex",          "live_birth", True,  "dog, no ab marker -> default fires"),
]


def _solve(program_path: Path) -> dict[str, set[str]]:
    """Run Clingo on the generated program and return predicate -> entity set."""
    ctl = clingo.Control(["--warn=none"])
    ctl.load(str(program_path))
    ctl.ground([("base", [])])

    atoms: list[str] = []
    with ctl.solve(yield_=True) as handle:
        for model in handle:
            atoms = [str(s) for s in model.symbols(shown=True)]
            break

    by_predicate: dict[str, set[str]] = {}
    for a in atoms:
        if "(" not in a:
            continue
        pred, rest = a.split("(", 1)
        arg = rest.rstrip(")")
        by_predicate.setdefault(pred, set()).add(arg)
    return by_predicate


def _check_asp(program_path: Path) -> tuple[bool, list[str]]:
    print("=" * 72)
    print("ASP round-trip: spike invariants on materialized program")
    print("=" * 72)
    print()

    by_pred = _solve(program_path)

    interesting = ("bird", "mammal", "can_fly", "live_birth", "ab_fly", "ab_live_birth")
    for p in interesting:
        print(f"  {p}/1 = {sorted(by_pred.get(p, set()))}")
    print()

    print("-" * 72)
    print(f"{'Entity':<16} {'Predicate':<14} {'Expect':<8} {'Got':<8} {'OK?':<5} Reason")
    print("-" * 72)
    failures: list[str] = []
    for check in SPIKE_INVARIANTS:
        got = check.entity in by_pred.get(check.predicate, set())
        ok = (got == check.expected)
        mark = "PASS" if ok else "FAIL"
        if not ok:
            failures.append(f"{check.entity}/{check.predicate}: expected {check.expected}, got {got}")
        print(
            f"{check.entity:<16} {check.predicate:<14} "
            f"{str(check.expected):<8} {str(got):<8} {mark:<5} {check.reason}"
        )
    print("-" * 72)
    print()
    return (len(failures) == 0), failures


def _check_kuzu(db_path: Path) -> tuple[bool, list[str]]:
    print("=" * 72)
    print("KuzuDB sanity: a few Cypher queries that must succeed")
    print("=" * 72)
    print()

    db = kuzu.Database(str(db_path))
    conn = kuzu.Connection(db)
    failures: list[str] = []

    def run_check(label: str, cypher: str, expected_in: set[str], col: int = 0) -> None:
        result = conn.execute(cypher)
        got: set[str] = set()
        while result.has_next():
            row = result.get_next()
            got.add(row[col])
        ok = expected_in.issubset(got)
        mark = "PASS" if ok else "FAIL"
        print(f"  {mark}  {label}")
        print(f"        cypher  = {cypher.strip()}")
        print(f"        expect subset {sorted(expected_in)}")
        print(f"        got     = {sorted(got)}")
        if not ok:
            missing = expected_in - got
            failures.append(f"{label}: missing {sorted(missing)}")

    # 1. Penguin should be a bird via transitive SubClassOf.
    run_check(
        "Penguins are birds (via SubClassOf transitive)",
        """
        MATCH (e:Entity {id: 'pingu'})-[:InstanceOf]->(c:Concept)
        -[:SubClassOf*0..3]->(parent:Concept)
        RETURN DISTINCT parent.id
        """,
        expected_in={"penguin", "bird", "animal"},
    )

    # 2. Find all entities that are abnormal for birds_fly.
    run_check(
        "Entities abnormal for the birds_fly rule",
        """
        MATCH (e:Entity)-[:AbnormalFor]->(r:DefeasibleRule {id: 'birds_fly'})
        RETURN e.id
        """,
        expected_in={"pingu", "strauss", "kira"},
    )

    # 3. Find entities with a known lacksProperty assertion.
    run_check(
        "Entities that explicitly lack flight_ability",
        """
        MATCH (e:Entity)-[:LacksProperty]->(p:Property {id: 'flight_ability'})
        RETURN e.id
        """,
        expected_in={"pingu", "strauss", "kira"},
    )

    print()
    return (len(failures) == 0), failures


def main() -> int:
    project_root = Path(__file__).resolve().parent.parent

    print("Rebuilding from YAML sources...")
    build(project_root)
    print()

    asp_ok, asp_failures = _check_asp(project_root / "build" / "program.lp")
    kuzu_ok, kuzu_failures = _check_kuzu(project_root / "build" / "kg.kuzu")

    print("=" * 72)
    print("M3 V1 ROUND-TRIP VERDICT")
    print("=" * 72)
    if asp_ok and kuzu_ok:
        print("ALL CHECKS PASS.")
        print()
        print("Validated:")
        print("  - YAML source files load into a typed, cross-referenced KG.")
        print("  - Materialized ASP program reproduces spike behavior.")
        print("  - KuzuDB index is queryable via Cypher, returns expected structure.")
        return 0
    else:
        print("FAILURES:")
        for f in (*asp_failures, *kuzu_failures):
            print(f"  - {f}")
        return 1


if __name__ == "__main__":
    sys.exit(main())

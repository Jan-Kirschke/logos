"""
Clingo-only spike for the Logos system.

Validates that Defeasible Logic via Answer Set Programming correctly
solves the Penguin Test before we invest in M1 (parser), M3 (KG), or
the LNN consistency checker.

Run:  python run_spike.py
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

try:
    import clingo
except ImportError:
    sys.stderr.write(
        "clingo Python bindings missing.\n"
        "Install with:  pip install clingo\n"
        "(Requires the clingo binary on the system as well.)\n"
    )
    sys.exit(1)


@dataclass
class TestCase:
    entity: str
    predicate: str
    expected: bool
    reason: str


def solve(files: list[Path]) -> list[str]:
    ctl = clingo.Control(["--warn=none"])
    for f in files:
        ctl.load(str(f))
    ctl.ground([("base", [])])

    atoms: list[str] = []
    with ctl.solve(yield_=True) as handle:
        for model in handle:
            atoms = [str(s) for s in model.symbols(shown=True)]
            break
    return atoms


def extract(predicate: str, atoms: list[str]) -> set[str]:
    prefix = f"{predicate}("
    return {a[len(prefix):-1] for a in atoms if a.startswith(prefix)}


def run_baseline(spike_dir: Path) -> tuple[bool, list[str]]:
    atoms = solve([spike_dir / "rules.lp", spike_dir / "facts.lp"])

    by_pred: dict[str, set[str]] = {}
    for pred in ("bird", "mammal", "can_fly", "live_birth", "ab_fly", "ab_live_birth"):
        by_pred[pred] = extract(pred, atoms)

    print("=" * 72)
    print("SPIKE 1: Baseline defeasible reasoning")
    print("=" * 72)
    print()
    print(f"  bird/1           = {sorted(by_pred['bird'])}")
    print(f"  mammal/1         = {sorted(by_pred['mammal'])}")
    print(f"  ab_fly/1         = {sorted(by_pred['ab_fly'])}")
    print(f"  ab_live_birth/1  = {sorted(by_pred['ab_live_birth'])}")
    print(f"  can_fly/1        = {sorted(by_pred['can_fly'])}")
    print(f"  live_birth/1     = {sorted(by_pred['live_birth'])}")
    print()

    cases = [
        TestCase("tweety",       "can_fly", True,  "sparrow -> bird, no ab_fly -> default fires"),
        TestCase("eddie",        "can_fly", True,  "eagle -> bird, no ab_fly -> default fires"),
        TestCase("rocky",        "can_fly", True,  "robin -> bird, no ab_fly -> default fires"),
        TestCase("mystery_bird", "can_fly", True,  "unknown species, only bird/1 known -> default fires"),
        TestCase("pingu",        "can_fly", False, "penguin -> bird AND ab_fly -> default BLOCKED"),
        TestCase("strauss",      "can_fly", False, "ostrich -> bird AND ab_fly -> default BLOCKED"),
        TestCase("kira",         "can_fly", False, "kiwi -> bird AND ab_fly -> default BLOCKED"),
        TestCase("batman",       "can_fly", True,  "bat: explicit can_fly rule overrides mammal default"),
        TestCase("rex",          "can_fly", False, "dog: mammal, not bird, no can_fly rule applies"),
        TestCase("perry",        "live_birth", False, "platypus -> mammal AND ab_live_birth -> default BLOCKED"),
        TestCase("rex",          "live_birth", True,  "dog -> mammal, no ab marker -> default fires"),
    ]

    print("-" * 72)
    print(f"{'Entity':<16} {'Predicate':<14} {'Expect':<8} {'Got':<8} {'OK?':<5} Reason")
    print("-" * 72)

    all_pass = True
    failures: list[str] = []
    for tc in cases:
        got = tc.entity in by_pred[tc.predicate]
        ok = (got == tc.expected)
        all_pass &= ok
        mark = "PASS" if ok else "FAIL"
        if not ok:
            failures.append(f"{tc.entity} {tc.predicate}: expected {tc.expected}, got {got}")
        print(f"{tc.entity:<16} {tc.predicate:<14} {str(tc.expected):<8} {str(got):<8} {mark:<5} {tc.reason}")
    print("-" * 72)
    print()
    return all_pass, failures


def run_nonmonotonic_demo(spike_dir: Path) -> bool:
    """Demonstrate non-monotonicity: adding a fact CHANGES a prior conclusion.

    This is the property classical FOL lacks. We add an ab_fly marker for
    mystery_bird at runtime and observe that can_fly(mystery_bird)
    disappears from the stable model.
    """
    print("=" * 72)
    print("SPIKE 2: Non-monotonicity demo")
    print("=" * 72)
    print()
    print("Adding fact:  ab_fly(mystery_bird).")
    print("Expectation:  can_fly(mystery_bird) DISAPPEARS from the stable model.")
    print("              (Classical FOL is monotone -- this would not happen.)")
    print()

    ctl = clingo.Control(["--warn=none"])
    ctl.load(str(spike_dir / "rules.lp"))
    ctl.load(str(spike_dir / "facts.lp"))
    ctl.add("override", [], "ab_fly(mystery_bird).")
    ctl.ground([("base", []), ("override", [])])

    atoms: list[str] = []
    with ctl.solve(yield_=True) as handle:
        for model in handle:
            atoms = [str(s) for s in model.symbols(shown=True)]
            break

    fliers = extract("can_fly", atoms)
    abnormals = extract("ab_fly", atoms)
    still_flies = "mystery_bird" in fliers
    now_abnormal = "mystery_bird" in abnormals

    print(f"  can_fly/1 after override = {sorted(fliers)}")
    print(f"  ab_fly/1 after override  = {sorted(abnormals)}")
    print()

    ok = now_abnormal and not still_flies
    if ok:
        print("PASS -- adding ab_fly(mystery_bird) defeated the default conclusion.")
        print("        This is non-monotonic reasoning working as intended.")
    else:
        print("FAIL -- non-monotonicity not observed.")
    print()
    return ok


def main() -> int:
    spike_dir = Path(__file__).parent

    baseline_ok, failures = run_baseline(spike_dir)
    nonmono_ok = run_nonmonotonic_demo(spike_dir)

    print("=" * 72)
    print("VERDICT")
    print("=" * 72)
    if baseline_ok and nonmono_ok:
        print("ALL SPIKES PASS.")
        print()
        print("Validated:")
        print("  - Penguin test resolved natively -- no Meta-Policy needed.")
        print("  - Default rules + ab-markers express defeasible logic cleanly.")
        print("  - Adding facts can defeat prior conclusions (non-monotonicity).")
        print()
        print("Foundational logic choice is sound. Safe to proceed to M3 V1.")
        return 0
    else:
        print("FAILURES detected:")
        for f in failures:
            print(f"  - {f}")
        if not nonmono_ok:
            print("  - non-monotonicity demo did not match expectations")
        return 1


if __name__ == "__main__":
    sys.exit(main())

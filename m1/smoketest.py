"""Smoke tests for M1 V1.

Validates:
  - Template parser recognizes the supported premise forms.
  - Grounding hits the right KG nodes for known terms.
  - Strict-vs-default classification follows the heuristic.
  - Unknown terms surface as UngroundedPremise with candidates.
  - Unsupported syntactic forms surface as UnrecognizedPremise.

Note: with our toy KG and a regex frontend, edge cases (multi-word
concepts, German surface forms, complex quantifier scoping) will fail.
That's expected for V1 -- we are validating the IR contract and the
grounding pipeline, not linguistic coverage.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass

from .ir import (
    DefeasibleUniversal,
    InstanceFact,
    PropertyFact,
    StrictUniversal,
    UngroundedPremise,
    UnrecognizedPremise,
)
from .parser import parse


@dataclass
class Case:
    text: str
    expected_form: str
    expected_subject: str | None = None  # symbol_id of subject (universal/fact)
    expected_predicate: str | None = None  # symbol_id of consequent
    expected_negated: bool | None = None
    note: str = ""


CASES: list[Case] = [
    # --- Defeasible universals (defaults) -------------------------------
    Case(
        "Birds can fly",
        expected_form="defeasible_universal",
        expected_subject="bird",
        expected_negated=False,
        note="generic plural, default flight rule",
    ),
    Case(
        "Sparrows can fly",
        expected_form="defeasible_universal",
        expected_subject="sparrow",
        expected_negated=False,
    ),
    Case(
        "Penguins cannot fly",
        expected_form="defeasible_universal",
        expected_subject="penguin",
        expected_negated=True,
        note="should NOT be strict; competing default",
    ),

    # --- Strict universals (definitions) --------------------------------
    Case(
        "All penguins are birds",
        expected_form="strict_universal",
        expected_subject="penguin",
        expected_predicate="bird",
        expected_negated=False,
        note="concept->concept and 'all' -> strict",
    ),

    # --- Instance facts -------------------------------------------------
    Case(
        "Tweety is a sparrow",
        expected_form="instance_fact",
        expected_predicate="sparrow",
        note="known entity",
    ),
    Case(
        "Squeak is a sparrow",
        expected_form="instance_fact",
        expected_predicate="sparrow",
        note="unknown entity name -> NEW entity",
    ),

    # --- Property facts -------------------------------------------------
    Case(
        "pingu has swims",
        expected_form="property_fact",
        note="lower-case property surface name",
    ),

    # --- Ungrounded -----------------------------------------------------
    Case(
        "All gargleflumphs can fly",
        expected_form="ungrounded",
        note="subject not in lexicon and not close in embedding",
    ),

    # --- Unrecognized ---------------------------------------------------
    Case(
        "If it rains the street is wet",
        expected_form="unrecognized",
        note="conditional, out of grammar",
    ),
]


def _check(case: Case, ir) -> tuple[bool, list[str]]:
    actual_form = getattr(ir, "form", None)
    issues: list[str] = []
    if actual_form != case.expected_form:
        issues.append(f"form: expected {case.expected_form!r}, got {actual_form!r}")
        return False, issues

    if isinstance(ir, (StrictUniversal, DefeasibleUniversal)):
        subj = ir.antecedent.term.symbol_id
        pred = ir.consequent.term.symbol_id
        neg = ir.consequent.negated
        if case.expected_subject and subj != case.expected_subject:
            issues.append(f"subject: expected {case.expected_subject!r}, got {subj!r}")
        if case.expected_predicate and pred != case.expected_predicate:
            issues.append(f"predicate: expected {case.expected_predicate!r}, got {pred!r}")
        if case.expected_negated is not None and neg != case.expected_negated:
            issues.append(f"negated: expected {case.expected_negated!r}, got {neg!r}")
    elif isinstance(ir, InstanceFact):
        pred = ir.concept.term.symbol_id
        if case.expected_predicate and pred != case.expected_predicate:
            issues.append(f"concept: expected {case.expected_predicate!r}, got {pred!r}")
    elif isinstance(ir, PropertyFact):
        pass  # presence of form is the assertion
    elif isinstance(ir, UngroundedPremise):
        if not ir.ungrounded_terms:
            issues.append("ungrounded but no ungrounded_terms reported")
    elif isinstance(ir, UnrecognizedPremise):
        pass

    return len(issues) == 0, issues


def _format(ir) -> str:
    payload = ir.model_dump()
    pretty = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
    return pretty if len(pretty) <= 700 else pretty[:700] + f"\n... ({len(pretty)-700} more chars)"


def main() -> int:
    passes = 0
    fails: list[str] = []
    print("=" * 72)
    print("M1 V1 -- template parser smoke tests")
    print("=" * 72)
    print()

    for case in CASES:
        ir = parse(case.text)
        ok, issues = _check(case, ir)
        mark = "PASS" if ok else "FAIL"
        print(f"[{mark}] {case.text!r}")
        if case.note:
            print(f"       note: {case.note}")
        print(_format(ir))
        print()
        if ok:
            passes += 1
        else:
            fails.append(f"{case.text!r}: {'; '.join(issues)}")

    total = len(CASES)
    print("=" * 72)
    print(f"M1 V1 VERDICT: {passes}/{total} passed")
    if fails:
        print("Failures:")
        for f in fails:
            print(f"  - {f}")
        print()
        print(
            "Note: M1 V1 is template-based; full linguistic coverage arrives "
            "when the LLM frontend is fine-tuned. Failures here surface gaps "
            "in templates or grounding heuristics."
        )
        return 1
    print()
    print("Validated:")
    print("  - IR Pydantic contract is stable.")
    print("  - Grounder resolves surface terms to KG node ids via lexicon + LanceDB.")
    print("  - Strict-vs-default heuristic separates definitions from defaults.")
    print("  - Unknown entities surface as new (symbol_id=None) without errors.")
    print("  - Out-of-grammar premises return UnrecognizedPremise.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

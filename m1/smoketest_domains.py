"""Grounding + question-parsing smoke for the new domains.

Confirms that the two-stage grounder maps new entity surfaces to the right
KG ids and grounds new predicate surfaces to a rule/property, and that the
yes/no question parser handles the new-domain phrasings. Torch-free and
deterministic.

Run as:  uv run python -m m1.smoketest_domains
"""

from __future__ import annotations

import sys

from orchestrator.question import parse_question

from .grounder import GrounderConfig, default_grounder

# surface -> expected entity id (exact, via the lexicon)
ENTITY_GROUNDING = [
    ("model_s", "model_s"),
    ("corolla", "corolla"),
    ("mercury", "mercury"),
    ("iron", "iron"),
    ("boa_constrictor", "boa_constrictor"),
    ("honeybee", "honeybee"),
    ("emu_bird", "emu_bird"),
]

# predicate surfaces that must ground to *some* rule/property node
PREDICATE_GROUNDING = ["has_wheels", "burns_fuel", "solid_at_room_temp",
                       "oviparous", "breathes_water"]

# question -> (entity_surface, predicate_surface)
QUESTION_PARSING = [
    ("Does model_s burns_fuel?", ("model_s", "burns_fuel")),
    ("Does pinta has_wheels?", ("pinta", "has_wheels")),
    ("Does mercury solid_at_room_temp?", ("mercury", "solid_at_room_temp")),
    ("Can peregrine fly?", ("peregrine", "can fly")),
    ("Can fire_ant fly?", ("fire_ant", "can fly")),
]


def main() -> int:
    print("=" * 72)
    print("M1 DOMAIN SMOKE -- grounding + question parsing")
    print("=" * 72)

    grounder = default_grounder()
    failures: list[str] = []

    def expect(label: str, cond: bool, reason: str) -> None:
        mark = "PASS" if cond else "FAIL"
        print(f"  [{mark}] {label}: {reason}")
        if not cond:
            failures.append(f"{label}: {reason}")

    print("\n-- entity grounding --")
    for surface, expected in ENTITY_GROUNDING:
        term = grounder.ground(surface, GrounderConfig(node_type_filter="entity"))
        expect(surface, term.symbol_id == expected,
               f"grounded to {term.symbol_id!r} (expected {expected!r})")

    print("\n-- predicate grounding --")
    for surface in PREDICATE_GROUNDING:
        term = grounder.ground(surface)
        expect(surface, term.is_grounded and term.symbol_id is not None,
               f"grounded to {term.symbol_id!r} ({term.node_type})")

    print("\n-- question parsing --")
    for q, (exp_ent, exp_pred) in QUESTION_PARSING:
        p = parse_question(q)
        ok = p is not None and p.entity_surface == exp_ent and p.predicate_surface == exp_pred
        got = None if p is None else (p.entity_surface, p.predicate_surface)
        expect(q, ok, f"parsed {got} (expected {(exp_ent, exp_pred)})")

    print()
    print("=" * 72)
    total = len(ENTITY_GROUNDING) + len(PREDICATE_GROUNDING) + len(QUESTION_PARSING)
    passed = total - len(failures)
    print(f"M1 DOMAIN VERDICT: {passed}/{total} passed")
    if failures:
        for f in failures:
            print(f"  - {f}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Generate (entity, predicate, label) training samples. Clingo is the oracle.

Three sample kinds (positives, hard-negatives from ab_marker, easy-negatives
from non-applicable rules). See DOCS.md 2.4.2.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import clingo

from m3.loader import load_kg
from m3.schema import KnowledgeGraph


class SampleKind(str, Enum):
    POSITIVE = "positive"
    HARD_NEGATIVE = "hard_negative"
    EASY_NEGATIVE = "easy_negative"


@dataclass(frozen=True)
class Sample:
    entity: str
    predicate: str
    label: int  # 1 for consistent, 0 for inconsistent
    kind: SampleKind


def _stable_model(program_path: Path) -> dict[str, set[str]]:
    """Compute the stable model and return predicate -> entity set."""
    ctl = clingo.Control(["--warn=none"])
    ctl.load(str(program_path))
    ctl.ground([("base", [])])

    by_pred: dict[str, set[str]] = {}
    with ctl.solve(yield_=True) as handle:
        for model in handle:
            current_by_pred: dict[str, set[str]] = {}
            for s in model.symbols(shown=True):
                atom = str(s)
                if "(" not in atom:
                    continue
                pred, rest = atom.split("(", 1)
                current_by_pred.setdefault(pred, set()).add(rest.rstrip(")"))
            by_pred = current_by_pred
    return by_pred


def generate_samples(
    project_root: Path,
    rng_seed: int = 42,
    easy_neg_multiplier: float = 1.0,
) -> list[Sample]:
    """Build the complete training set from the materialized KG + ASP.

    Args:
        project_root: Repo root containing build/program.lp and the
            ontology / facts / rules trees.
        rng_seed: Determinism for easy-negative sampling.
        easy_neg_multiplier: Number of easy negatives sampled, as a
            multiple of (positives + hard_negatives). Set to 0 to skip.
    """
    kg: KnowledgeGraph = load_kg(project_root)
    by_pred = _stable_model(project_root / "build" / "program.lp")

    # The predicates we care about are the consequents of defeasible
    # rules (can_fly, live_birth, ...). Extending to property predicates
    # is straightforward but deferred.
    rule_predicates = {r.consequent_predicate for r in kg.rules.values()}
    predicate_to_rule = {
        r.consequent_predicate: r for r in kg.rules.values()
    }

    samples: list[Sample] = []
    used_pairs: set[tuple[str, str]] = set()

    # Positives: atoms in the stable model.
    for pred in rule_predicates:
        for ent in sorted(by_pred.get(pred, set())):
            samples.append(Sample(ent, pred, 1, SampleKind.POSITIVE))
            used_pairs.add((ent, pred))

    # Hard negatives: entity in antecedent_population AND in ab_marker
    # (the default would fire but is explicitly blocked, e.g. pingu/can_fly).
    for r in kg.rules.values():
        antecedent_pop = by_pred.get(r.antecedent_concept, set())
        blocked = by_pred.get(r.ab_marker, set())
        for ent in sorted(antecedent_pop & blocked):
            pair = (ent, r.consequent_predicate)
            if pair in used_pairs:
                continue
            samples.append(
                Sample(ent, r.consequent_predicate, 0, SampleKind.HARD_NEGATIVE)
            )
            used_pairs.add(pair)

    # Easy negatives: predicate's antecedent is not satisfied (e.g. rex/can_fly).
    rng = random.Random(rng_seed)
    n_target = int((len(samples)) * easy_neg_multiplier)
    all_entities = sorted(kg.entities)
    candidates: list[tuple[str, str]] = []
    for ent in all_entities:
        for pred in rule_predicates:
            pair = (ent, pred)
            if pair in used_pairs:
                continue
            r = predicate_to_rule[pred]
            if ent in by_pred.get(r.antecedent_concept, set()):
                # Antecedent satisfied: would be a stable-model positive, not easy negative.
                continue
            candidates.append(pair)
    rng.shuffle(candidates)
    for ent, pred in candidates[:n_target]:
        samples.append(Sample(ent, pred, 0, SampleKind.EASY_NEGATIVE))
        used_pairs.add((ent, pred))

    return samples


def summarize(samples: list[Sample]) -> dict[str, int]:
    counts: dict[str, int] = {k.value: 0 for k in SampleKind}
    for s in samples:
        counts[s.kind.value] += 1
    counts["total"] = len(samples)
    counts["positives"] = sum(1 for s in samples if s.label == 1)
    counts["negatives"] = sum(1 for s in samples if s.label == 0)
    return counts


if __name__ == "__main__":
    from pprint import pprint

    root = Path(__file__).resolve().parent.parent
    samples = generate_samples(root)
    pprint(summarize(samples))
    print()
    for s in samples:
        print(f"  {s.kind.value:<15} label={s.label}  {s.predicate}({s.entity})")

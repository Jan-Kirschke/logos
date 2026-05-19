"""Generate training samples for the LNN consistency classifier.

A sample is a (entity, predicate, label) triple, where:
  - label = 1 if predicate(entity) is derivable in the Clingo stable model
  - label = 0 otherwise

Three flavours of negatives matter (see plan §2.5.4):

  POSITIVE       Real atom in the stable model (e.g. can_fly(tweety)).
  HARD_NEGATIVE  Plausible but blocked by an ab-marker. The most
                 informative source: any (entity, predicate) where
                 predicate is the consequent of a defeasible rule whose
                 antecedent the entity satisfies, AND the entity is in
                 the ab-marker list. Example: (pingu, can_fly).
  EASY_NEGATIVE  A predicate that does not apply at all. Sampled by
                 pairing entities with rule-consequents whose antecedent
                 they do NOT satisfy. Example: (rex, can_fly) -- a dog
                 isn't a bird.

Class balance is per-source: we keep all positives + all hard
negatives, and sample easy negatives to roughly match.

This is the source-of-truth oracle for V1: Clingo provides ground
truth, LanceDB provides embeddings, the LNN learns to mimic the
oracle's consistency judgment.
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
            for s in model.symbols(shown=True):
                atom = str(s)
                if "(" not in atom:
                    continue
                pred, rest = atom.split("(", 1)
                by_pred.setdefault(pred, set()).add(rest.rstrip(")"))
            break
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

    # ---- POSITIVES: actual atoms from the stable model ----
    for pred in rule_predicates:
        for ent in sorted(by_pred.get(pred, set())):
            samples.append(Sample(ent, pred, 1, SampleKind.POSITIVE))
            used_pairs.add((ent, pred))

    # ---- HARD NEGATIVES: defaulted-but-blocked cases ----
    # For each rule R, find entities that satisfy R.antecedent_concept
    # (so the default would normally fire) AND have R.ab_marker set
    # (so it's blocked). These are exactly the cases like (pingu, can_fly).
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

    # ---- EASY NEGATIVES: predicate doesn't apply at all ----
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
                # Antecedent satisfied -> not really an "easy" negative;
                # would be a stable-model positive. Skip.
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

"""Generate (entity, predicate, label) training samples. Clingo is the oracle.

Three sample kinds (positives, hard-negatives from ab_marker, easy-negatives
from non-applicable rules). See DOCS.md 2.4.2.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import clingo

from m3.loader import load_kg
from m3.runtime import published_version
from m3.schema import KnowledgeGraph


class SampleKind(str, Enum):
    POSITIVE = "positive"
    HARD_NEGATIVE = "hard_negative"
    EASY_NEGATIVE = "easy_negative"


@dataclass(frozen=True)
class Sample:
    entity: str
    predicate: str
    label: int  # 1 for confirmed, 0 for explicitly refuted
    kind: SampleKind
    truth_status: str = "confirmed"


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
    published_version(project_root)
    kg: KnowledgeGraph = load_kg(project_root)
    by_pred = _stable_model(project_root / "build" / "program.lp")

    # The predicates we care about are the consequents of defeasible
    # rules (can_fly, live_birth, ...). Extending to property predicates
    # is straightforward but deferred.
    rule_predicates = {r.consequent_predicate for r in kg.rules.values()}
    samples: list[Sample] = []
    used_pairs: set[tuple[str, str]] = set()

    def support_pairs(name: str) -> set[tuple[str, str]]:
        pairs: set[tuple[str, str]] = set()
        for raw in by_pred.get(name, set()):
            values = [part.strip() for part in raw.split(",")]
            if len(values) >= 2:
                pairs.add((values[0], values[1]))
        return pairs

    positive_support = support_pairs("positive_support")
    negative_support = support_pairs("negative_support")
    conflicted = support_pairs("conflicted_predicate")

    # Only stable-model positives without a negative/conflict counterpart are confirmed.
    for pred in rule_predicates:
        for ent in sorted(by_pred.get(pred, set())):
            pair = (pred, ent)
            if pair in conflicted or pair in negative_support:
                continue
            samples.append(Sample(ent, pred, 1, SampleKind.POSITIVE, "confirmed"))
            used_pairs.add(pair)

    # Explicit negative support is trainable; a blocked default alone is unknown.
    for pred, ent in sorted(negative_support):
        pair = (pred, ent)
        if pair in used_pairs or pair in conflicted:
            continue
        samples.append(Sample(ent, pred, 0, SampleKind.HARD_NEGATIVE, "refuted"))
        used_pairs.add(pair)

    # Do not synthesize easy negatives from absent derivations: absence is unknown.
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

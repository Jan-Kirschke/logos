"""Conservative aggregation of Clingo answer sets for one ground atom."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

from pydantic import BaseModel, ConfigDict

TruthStatus = Literal["confirmed", "refuted", "unknown", "conflicted"]


class SymbolicEvaluation(BaseModel):
    model_config = ConfigDict(frozen=True)

    truth_status: TruthStatus
    holds: bool | None
    model_statuses: list[TruthStatus]
    reason: str


def evaluate_predicate_models(
    models: Iterable[Iterable[str]], predicate: str, entity: str
) -> SymbolicEvaluation:
    """Return a status only if all stable models agree on the queried atom."""
    positive_atom = f"{predicate}({entity})"
    negative_atom = f"negative_predicate({predicate},{entity})"
    conflict_atom = f"conflicted_predicate({predicate},{entity})"
    statuses: set[TruthStatus] = set()
    for model in models:
        atoms = set(model)
        positive = positive_atom in atoms
        negative = negative_atom in atoms
        conflicted = conflict_atom in atoms
        if (positive and negative) or conflicted:
            statuses.add("conflicted")
        elif positive:
            statuses.add("confirmed")
        elif negative:
            statuses.add("refuted")
        else:
            statuses.add("unknown")

    if not statuses:
        return SymbolicEvaluation(
            truth_status="unknown",
            holds=None,
            model_statuses=[],
            reason="No stable model was available.",
        )
    distinct_statuses = sorted(statuses)
    if len(distinct_statuses) > 1:
        return SymbolicEvaluation(
            truth_status="unknown",
            holds=None,
            model_statuses=distinct_statuses,
            reason="Equally valid stable models disagree; no answer is uniquely entailed.",
        )

    status = distinct_statuses[0]
    holds = True if status == "confirmed" else False if status == "refuted" else None
    reason = {
        "confirmed": "Every stable model supports the positive atom.",
        "refuted": "Every stable model supports the explicit negative atom.",
        "unknown": "No stable model supports either polarity.",
        "conflicted": "Every stable model contains positive and negative support.",
    }[status]
    return SymbolicEvaluation(
        truth_status=status,
        holds=holds,
        model_statuses=distinct_statuses,
        reason=reason,
    )

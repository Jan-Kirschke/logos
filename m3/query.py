"""Direct, context-aware truth evaluation over canonical assertions."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .schema import (
    Assertion,
    AssertionCondition,
    AssertionValue,
    BooleanValue,
    DatePoint,
    EntityValue,
    EvidenceReference,
    KnowledgeGraph,
    MeasurementValue,
    SourceVersion,
)

TruthStatus = Literal["confirmed", "refuted", "unknown", "conflicted"]
ScopeReason = Literal[
    "conditions_required",
    "validity_unspecified",
    "validity_requires_valid_at",
    "validity_outside_requested_time",
    "validity_precision_unknown",
]


class StructuredQuery(BaseModel):
    """A fully identified assertion question, with optional context and time."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: str
    predicate: str
    object: AssertionValue | None = None
    conditions: list[AssertionCondition] = Field(default_factory=list)
    known_at: datetime | None = None
    valid_at: DatePoint | None = None
    context_id: str | None = None

    @field_validator("known_at")
    @classmethod
    def _known_at_is_aware_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("known_at must include a timezone")
        return value.astimezone(UTC)


class ScopedAssertion(BaseModel):
    assertion: Assertion
    reason: ScopeReason


class QueryResult(BaseModel):
    subject: str
    context_id: str | None = None
    workspace_status: Literal["open", "answered", "blocked", "archived"] | None = None
    premise_statuses: dict[str, str] | None = None
    open_gaps: list[dict[str, str]] | None = None
    predicate: str
    object: AssertionValue | None
    conditions: list[AssertionCondition]
    known_at: datetime | None
    valid_at: DatePoint | None
    truth_status: TruthStatus
    holds: bool | None
    positive_assertions: list[Assertion]
    negative_assertions: list[Assertion]
    scoped_assertions: list[ScopedAssertion]
    evidence: list[EvidenceReference]
    source_versions: list[SourceVersion]
    reason: str


def query_assertions(
    kg: KnowledgeGraph,
    *,
    subject: str,
    predicate: str,
    object: AssertionValue | None = None,
    conditions: list[AssertionCondition] | None = None,
    known_at: datetime | None = None,
    valid_at: DatePoint | None = None,
    context_id: str | None = None,
) -> QueryResult:
    """Evaluate explicit positive/negative support without a closed-world default."""
    query = StructuredQuery(
        subject=subject,
        predicate=predicate,
        object=object,
        conditions=conditions or [],
        known_at=known_at,
        valid_at=valid_at,
        context_id=context_id,
    )
    entity = kg.entities.get(query.subject)
    relation = kg.properties.get(query.predicate)
    if entity is None:
        raise ValueError(f"unknown query subject {query.subject!r}")
    if relation is None:
        raise ValueError(f"unknown query predicate {query.predicate!r}")
    if query.object is not None:
        _validate_value(kg, query.object, relation.object_type, relation.object_types, relation.unit_ids)
    for condition in query.conditions:
        condition_relation = kg.properties.get(condition.key)
        if condition_relation is None:
            raise ValueError(f"unknown query condition relation {condition.key!r}")
        _validate_value(
            kg,
            condition.value,
            condition_relation.object_type,
            condition_relation.object_types,
            condition_relation.unit_ids,
        )

    query_conditions = {
        condition.model_dump_json() for condition in query.conditions
    }
    scoped: list[ScopedAssertion] = []
    applicable: list[Assertion] = []
    for assertion in kg.assertions_as_known_at(query.known_at):
        if assertion.subject != query.subject or assertion.predicate != query.predicate:
            continue
        expected_object = query.object
        if expected_object is None and relation.object_type == "boolean":
            expected_object = BooleanValue(value=True)
        if expected_object is not None and assertion.object != expected_object:
            continue

        assertion_conditions = {
            condition.model_dump_json() for condition in assertion.conditions
        }
        if not assertion_conditions.issubset(query_conditions):
            scoped.append(ScopedAssertion(assertion=assertion, reason="conditions_required"))
            continue

        if query.valid_at is not None:
            validity = assertion.is_valid_at(query.valid_at)
            if validity is False:
                scoped.append(
                    ScopedAssertion(
                        assertion=assertion, reason="validity_outside_requested_time"
                    )
                )
                continue
            if validity is None:
                reason: ScopeReason = (
                    "validity_unspecified"
                    if assertion.validity.kind == "unspecified"
                    else "validity_precision_unknown"
                )
                scoped.append(ScopedAssertion(assertion=assertion, reason=reason))
                continue
        elif assertion.validity.kind == "interval":
            scoped.append(
                ScopedAssertion(assertion=assertion, reason="validity_requires_valid_at")
            )
            continue

        applicable.append(assertion)

    positive = [item for item in applicable if item.polarity == "positive"]
    negative = [item for item in applicable if item.polarity == "negative"]
    conflicted_revision_ids = _conflicted_revision_ids(kg, applicable, query.known_at)
    object_conflict = bool({item.object.model_dump_json() for item in positive} & {
        item.object.model_dump_json() for item in negative
    })
    cardinality_conflict = (
        query.object is None
        and relation.object_type != "boolean"
        and relation.cardinality == "one"
        and len({item.object.model_dump_json() for item in positive}) > 1
    )

    broad_nonboolean_query = query.object is None and relation.object_type != "boolean"
    contradictory_support = (
        (positive and negative and not broad_nonboolean_query)
        or object_conflict
        or cardinality_conflict
        or conflicted_revision_ids
    )
    if contradictory_support:
        status: TruthStatus = "conflicted"
        holds = None
        reason = "positive and negative support or a published unresolved conflict exists"
    elif positive:
        status = "confirmed"
        holds = True
        reason = "matching positive assertion support exists"
    elif negative and (query.object is not None or relation.object_type == "boolean"):
        status = "refuted"
        holds = False
        reason = "matching explicit negative assertion support exists"
    else:
        status = "unknown"
        holds = None
        reason = "no applicable positive or negative support exists"

    relevant = [*positive, *negative]
    evidence_by_id = {item.id: item for item in kg.evidence}
    evidence_ids = list(dict.fromkeys(
        evidence_id for assertion in relevant for evidence_id in assertion.evidence_ids
    ))
    evidence = [evidence_by_id[item] for item in evidence_ids if item in evidence_by_id]
    source_versions_by_id = {item.id: item for item in kg.source_versions}
    source_version_ids = list(dict.fromkeys(item.source_version_id for item in evidence))
    source_versions = [
        source_versions_by_id[item] for item in source_version_ids if item in source_versions_by_id
    ]

    return QueryResult(
        subject=query.subject,
        context_id=query.context_id,
        predicate=query.predicate,
        object=query.object,
        conditions=query.conditions,
        known_at=query.known_at,
        valid_at=query.valid_at,
        truth_status=status,
        holds=holds,
        positive_assertions=positive,
        negative_assertions=negative,
        scoped_assertions=scoped,
        evidence=evidence,
        source_versions=source_versions,
        reason=reason,
    )


def _validate_value(
    kg: KnowledgeGraph,
    value: AssertionValue,
    expected_kind: str,
    expected_types: list[str],
    unit_ids: list[str],
) -> None:
    if value.kind != expected_kind:
        raise ValueError(f"query value must be {expected_kind!r}, got {value.kind!r}")
    if isinstance(value, EntityValue):
        target = kg.entities.get(value.entity_id)
        if target is None:
            raise ValueError(f"unknown query object entity {value.entity_id!r}")
        if expected_types and not _has_type(kg, target.all_types, expected_types):
            raise ValueError(f"query object {value.entity_id!r} has incompatible type")
    elif isinstance(value, MeasurementValue) and value.unit_id not in unit_ids:
        raise ValueError(f"query measurement uses unsupported unit {value.unit_id!r}")


def _has_type(kg: KnowledgeGraph, type_ids: list[str], expected: list[str]) -> bool:
    pending = list(type_ids)
    seen: set[str] = set()
    while pending:
        current = pending.pop()
        if current in expected:
            return True
        if current in seen or current not in kg.concepts:
            continue
        seen.add(current)
        pending.extend(kg.concepts[current].subClassOf)
    return False


def _conflicted_revision_ids(
    kg: KnowledgeGraph, assertions: list[Assertion], known_at: datetime | None
) -> set[str]:
    cutoff = known_at.astimezone(UTC) if known_at is not None else None
    latest = {}
    assertion_ids = {item.id for item in assertions}
    for revision in kg.revisions:
        if revision.assertion_id not in assertion_ids:
            continue
        if cutoff is not None and revision.recorded_at > cutoff:
            continue
        previous = latest.get(revision.assertion_id)
        if previous is None or revision.recorded_at > previous.recorded_at:
            latest[revision.assertion_id] = revision
    return {
        assertion_id
        for assertion_id, revision in latest.items()
        if revision.decision == "conflicted"
    }

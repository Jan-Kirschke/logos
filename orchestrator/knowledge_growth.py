"""Auditable staging for autonomously discovered knowledge."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

import requests
import yaml
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, model_validator

from m3.loader import load_kg
from m3.reputation import SourceEvaluator
from m3.schema import (
    Assertion,
    AssertionCondition,
    AssertionValue,
    BooleanValue,
    DateBoundary,
    IntervalValidity,
    KnowledgeGraph,
    Source,
    SourceMetrics,
    TimelessValidity,
    UnspecifiedValidity,
    normalize_alias,
)


class KnowledgeClaim(BaseModel):
    """A canonical assertion plus its staging domain and proposal kind."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    assertion: Assertion
    domain: str
    kind: Literal["fact", "concept", "property", "rule"] = "fact"

    @model_validator(mode="before")
    @classmethod
    def normalize_legacy_claim(cls, value: object) -> object:
        if not isinstance(value, dict) or "assertion" in value:
            return value
        legacy = dict(value)
        claim_value = legacy.pop("value", None)
        if not isinstance(claim_value, bool):
            raise ValueError("Legacy candidate value must be a boolean")
        assertion = Assertion(
            subject=legacy.pop("subject"),
            predicate=legacy.pop("predicate"),
            object=BooleanValue(value=True),
            polarity="positive" if claim_value else "negative",
            conditions=legacy.pop("conditions", None) or [],
        )
        return {
            "assertion": assertion,
            "domain": legacy["domain"],
            "kind": legacy.get("kind", "fact"),
        }

    @model_validator(mode="after")
    def normalize_boolean_value(self) -> KnowledgeClaim:
        assertion = self.assertion
        if isinstance(assertion.object, BooleanValue) and not assertion.object.value:
            object.__setattr__(
                self,
                "assertion",
                Assertion(
                    subject=assertion.subject,
                    predicate=assertion.predicate,
                    object=BooleanValue(value=True),
                    polarity="positive" if self.value else "negative",
                    conditions=assertion.conditions,
                    validity=assertion.validity,
                    evidence_ids=assertion.evidence_ids,
                    premise_ids=assertion.premise_ids,
                    rule_ids=assertion.rule_ids,
                ),
            )
        return self

    @property
    def subject(self) -> str:
        return self.assertion.subject

    @property
    def predicate(self) -> str:
        return self.assertion.predicate

    @property
    def conditions(self) -> list[AssertionCondition]:
        return self.assertion.conditions

    @property
    def value(self) -> bool:
        if not isinstance(self.assertion.object, BooleanValue):
            raise ValueError("Only boolean claims can be automatically promoted")
        return (
            self.assertion.object.value
            if self.assertion.polarity == "positive"
            else not self.assertion.object.value
        )


class VerifiedPublicationMetadata(BaseModel):
    """Publication facts checked against a non-LLM metadata record."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    canonical_work_id: str
    version_id: str
    verification_ref: str
    verified_by: str
    verified_at: datetime
    title: str
    url: str | None = None
    authors: list[str] | None = None
    venue: str | None = None
    published_date: str | None = None
    citations: StrictInt | None = Field(default=None, ge=0)
    impact_factor: float | None = Field(default=None, ge=0.0)
    peer_reviewed: StrictBool | None = None
    origin_ids: list[str] | None = None

    @model_validator(mode="after")
    def validate_verification_record(self) -> VerifiedPublicationMetadata:
        if not self.canonical_work_id.strip() or not self.version_id.strip():
            raise ValueError("Verified metadata requires canonical work and version IDs")
        if not self.verification_ref.strip() or not self.verified_by.strip():
            raise ValueError("Verified metadata requires an external verification reference")
        if not self.title.strip():
            raise ValueError("Verified metadata requires a publication title")
        if self.verified_at.tzinfo is None or self.verified_at.utcoffset() is None:
            raise ValueError("verified_at must include a timezone")
        if self.published_date is not None:
            try:
                datetime.strptime(self.published_date, "%Y-%m-%d")
            except ValueError:
                try:
                    if len(self.published_date) != 4:
                        raise ValueError
                    datetime.strptime(self.published_date, "%Y")
                except ValueError as exc:
                    raise ValueError("published_date must be a year or ISO date") from exc
        for values, name in ((self.authors, "authors"), (self.origin_ids, "origin_ids")):
            if values is not None and any(not item.strip() for item in values):
                raise ValueError(f"{name} entries must not be empty")
            if values is not None and len({normalize_alias(item) for item in values}) != len(values):
                raise ValueError(f"{name} entries must be unique")
        return self


class Evidence(BaseModel):
    """A linked passage with optional independently verified metadata."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = ""
    work_id: str
    source_version: str | None = None
    title: str
    url: str
    authors: list[str] | None = None
    venue: str | None = None
    published_date: str | None = None
    excerpt: str
    peer_reviewed: StrictBool | None = None
    # Legacy cache retained for YAML compatibility; promotion recalculates from verified metadata.
    sts: float | None = Field(default=None, ge=0.0, le=1.0)
    stance: Literal["support", "contradict"] = "support"
    citations: StrictInt | None = Field(default=None, ge=0)
    verified_metadata: VerifiedPublicationMetadata | None = None

    def score_at(self, evaluated_at: datetime) -> float | None:
        metadata = self.verified_metadata
        if metadata is None or metadata.verified_at > evaluated_at:
            return None
        if (
            not metadata.authors
            or metadata.origin_ids is None
            or metadata.published_date is None
            or metadata.citations is None
            or metadata.peer_reviewed is None
            or (metadata.peer_reviewed and metadata.impact_factor is None)
        ):
            return None
        source = Source(
            id="source_" + hashlib.sha256(
                metadata.canonical_work_id.encode("utf-8")
            ).hexdigest()[:16],
            type="academic_paper" if metadata.peer_reviewed else "preprint",
            url=metadata.url,
            title=metadata.title,
            authors=metadata.authors,
            venue=metadata.venue,
            publish_date=metadata.published_date,
            retrieved_date=metadata.verified_at.date().isoformat(),
            version=metadata.version_id,
            metrics=SourceMetrics(
                citations=metadata.citations,
                impact_factor=metadata.impact_factor or 0.0,
                peer_reviewed=metadata.peer_reviewed,
            ),
        )
        return SourceEvaluator().calculate_sts(source, as_of=evaluated_at)

    @model_validator(mode="after")
    def assign_stable_id(self) -> Evidence:
        passage = " ".join(self.excerpt.split())
        metadata = self.verified_metadata
        identity = "\x1f".join(
            (
                normalize_alias(metadata.canonical_work_id if metadata else self.work_id),
                normalize_alias(
                    metadata.version_id if metadata else self.source_version or ""
                ),
                passage,
            )
        )
        expected = "evidence_" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
        if self.id and self.id != expected:
            raise ValueError("Evidence.id does not match its normalized source passage")
        object.__setattr__(self, "id", expected)
        return self


class KnowledgeCandidate(BaseModel):
    """A claim and its evidence while it is outside the canonical KG."""

    model_config = ConfigDict(extra="forbid")

    id: str = ""
    claim: KnowledgeClaim
    evidence: list[Evidence] = Field(default_factory=list)
    status: Literal["pending", "promoted", "needs_review", "conflict"] = "pending"

    @model_validator(mode="after")
    def assign_stable_id(self) -> KnowledgeCandidate:
        if self.id:
            return self
        assertion = self.claim.assertion
        if (
            isinstance(assertion.object, BooleanValue)
            and assertion.object.value
            and isinstance(assertion.validity, UnspecifiedValidity)
        ):
            identity_parts = [
                self.claim.kind,
                self.claim.domain,
                self.claim.subject,
                self.claim.predicate,
                str(self.claim.value).lower(),
            ]
            if self.claim.conditions:
                conditions = {
                    json.dumps(item.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
                    for item in self.claim.conditions
                }
                identity_parts.append(json.dumps(sorted(conditions), ensure_ascii=False))
            identity = "\x1f".join(identity_parts)
        else:
            identity = "\x1f".join(
                (self.claim.kind, self.claim.domain, assertion.id)
            )
        self.id = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20]
        return self


class CandidateRepository:
    """Store one human-readable YAML document per candidate."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def stage_unverified(self, origin: str, payload: dict) -> Path:
        """Bewahrt Legacy-Vorschläge ohne Quellenbewertung oder Übernahmerechte."""
        record = {"status": "needs_review", "origin": origin, "payload": payload}
        identity = json.dumps(record, sort_keys=True, ensure_ascii=False)
        proposal_id = hashlib.sha256(identity.encode("utf-8")).hexdigest()
        path = self.root / "unverified" / f"{proposal_id}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".yaml.tmp")
        temporary.write_text(
            yaml.safe_dump(record, sort_keys=False, allow_unicode=True), encoding="utf-8"
        )
        temporary.replace(path)
        return path

    def merge(self, candidate: KnowledgeCandidate) -> KnowledgeCandidate:
        """Read and merge evidence for this assertion without writing files."""
        if not self.root.exists():
            return candidate.model_copy(deep=True)

        stored = candidate.model_copy(deep=True)
        matches: list[KnowledgeCandidate] = []
        for path in sorted(self.root.glob("*.yaml")):
            existing = KnowledgeCandidate.model_validate(
                yaml.safe_load(path.read_text(encoding="utf-8"))
            )
            if existing.id == candidate.id and (
                existing.claim.assertion.id != candidate.claim.assertion.id
            ):
                raise ValueError(f"Candidate ID collision at {path}")
            if existing.claim.assertion.id == candidate.claim.assertion.id:
                matches.append(existing)

        if matches:
            stored = matches[0].model_copy(deep=True)
            for existing in matches[1:]:
                self._merge_evidence(stored, existing.evidence)
            self._merge_evidence(stored, candidate.evidence)
            if candidate.status != "pending":
                stored.status = candidate.status
        return stored

    def related_candidates(self, candidate: KnowledgeCandidate) -> list[KnowledgeCandidate]:
        """Return open same-relation candidates for context-aware comparison by policy."""
        if candidate.claim.kind != "fact" or not self.root.exists():
            return []
        related = []
        for path in sorted(self.root.glob("*.yaml")):
            other = KnowledgeCandidate.model_validate(
                yaml.safe_load(path.read_text(encoding="utf-8"))
            )
            if (
                other.status != "promoted"
                and other.claim.kind == "fact"
                and other.claim.assertion.id != candidate.claim.assertion.id
                and other.claim.assertion.subject == candidate.claim.assertion.subject
                and other.claim.assertion.predicate == candidate.claim.assertion.predicate
            ):
                related.append(other)
        return related

    @staticmethod
    def _merge_evidence(candidate: KnowledgeCandidate, evidence: list[Evidence]) -> None:
        positions = {item.id: index for index, item in enumerate(candidate.evidence)}
        for item in evidence:
            if item.id not in positions:
                positions[item.id] = len(candidate.evidence)
                candidate.evidence.append(item)
                continue
            index = positions[item.id]
            current = candidate.evidence[index]
            if item.verified_metadata is not None and (
                current.verified_metadata is None
                or item.verified_metadata.verified_at > current.verified_metadata.verified_at
            ):
                candidate.evidence[index] = item
            elif (
                current.verified_metadata is None
                and item.verified_metadata is None
                and item.sts is not None
                and (current.sts is None or item.sts > current.sts)
            ):
                candidate.evidence[index] = item

    def save(self, candidate: KnowledgeCandidate) -> KnowledgeCandidate:
        stored = self.merge(candidate)
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.root / f"{stored.id}.yaml"
        temporary = path.with_suffix(".yaml.tmp")
        temporary.write_text(
            yaml.safe_dump(
                stored.model_dump(mode="json"),
                sort_keys=False,
                allow_unicode=True,
            ),
            encoding="utf-8",
        )
        temporary.replace(path)
        return stored

    def get(self, candidate_id: str) -> KnowledgeCandidate:
        path = self.root / f"{candidate_id}.yaml"
        return KnowledgeCandidate.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


class PromotionDecision(BaseModel):
    """Deterministic result of evaluating a staged candidate."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    action: Literal["promote", "keep", "needs_review", "conflict"]
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str


_Comparison = Literal["same", "conflict", "separate", "uncertain", "overlap"]


def _active_assertions(kg: KnowledgeGraph) -> list[Assertion]:
    assertions = {item.id: item for item in kg.assertions_as_known_at()}
    for entity in kg.entities.values():
        for property_assertions, polarity in (
            (entity.hasProperty, "positive"),
            (entity.lacksProperty, "negative"),
        ):
            for item in property_assertions:
                relation = kg.properties.get(item.property)
                if relation is None or relation.object_type != "boolean":
                    continue
                assertion = Assertion(
                    subject=entity.id,
                    predicate=item.property,
                    object=BooleanValue(value=True),
                    polarity=polarity,
                )
                assertions.setdefault(assertion.id, assertion)
    return sorted(assertions.values(), key=lambda item: item.id)


def _condition_relation(left: Assertion, right: Assertion) -> _Comparison:
    left_values: dict[str, set[str]] = {}
    right_values: dict[str, set[str]] = {}
    for assertion, values in ((left, left_values), (right, right_values)):
        for condition in assertion.conditions:
            values.setdefault(condition.key, set()).add(condition.value.model_dump_json())
    if left_values == right_values:
        return "same"
    if any(
        left_values[key].isdisjoint(right_values[key])
        for key in left_values.keys() & right_values.keys()
    ):
        return "separate"
    return "uncertain"


def _boundary_start(boundary: DateBoundary) -> int | float | None:
    if boundary.state == "open":
        return float("-inf")
    if boundary.state == "unknown":
        return None
    return boundary.value.bounds()[0]


def _boundary_end(boundary: DateBoundary) -> int | float | None:
    if boundary.state == "open":
        return float("inf")
    if boundary.state == "unknown":
        return None
    start, after = boundary.value.bounds()
    return start if boundary.value.precision == "day" else after


def _intervals_separated(left: IntervalValidity, right: IntervalValidity) -> bool:
    return (
        (_boundary_end(left.valid_to) is not None)
        and (_boundary_start(right.valid_from) is not None)
        and _boundary_end(left.valid_to) <= _boundary_start(right.valid_from)
    ) or (
        (_boundary_end(right.valid_to) is not None)
        and (_boundary_start(left.valid_from) is not None)
        and _boundary_end(right.valid_to) <= _boundary_start(left.valid_from)
    )


def _time_relation(left: Assertion, right: Assertion) -> _Comparison:
    left_validity, right_validity = left.validity, right.validity
    if isinstance(left_validity, UnspecifiedValidity) or isinstance(
        right_validity, UnspecifiedValidity
    ):
        return "same" if isinstance(left_validity, UnspecifiedValidity) and isinstance(
            right_validity, UnspecifiedValidity
        ) else "uncertain"
    if isinstance(left_validity, TimelessValidity) and isinstance(
        right_validity, TimelessValidity
    ):
        return "same"
    if isinstance(left_validity, TimelessValidity) or isinstance(
        right_validity, TimelessValidity
    ):
        return "overlap"
    if not isinstance(left_validity, IntervalValidity) or not isinstance(
        right_validity, IntervalValidity
    ):
        return "uncertain"
    if _intervals_separated(left_validity, right_validity):
        return "separate"

    boundaries = (
        left_validity.valid_from,
        left_validity.valid_to,
        right_validity.valid_from,
        right_validity.valid_to,
    )
    if any(
        boundary.state == "unknown"
        or (
            boundary.state == "date"
            and boundary.value.precision != "day"
        )
        for boundary in boundaries
    ):
        return "uncertain"

    left_start = _boundary_start(left_validity.valid_from)
    left_end = _boundary_end(left_validity.valid_to)
    right_start = _boundary_start(right_validity.valid_from)
    right_end = _boundary_end(right_validity.valid_to)
    if max(left_start, right_start) >= min(left_end, right_end):
        return "separate"
    if left_validity == right_validity:
        return "same"
    return "overlap"


def _effective_value(assertion: Assertion) -> tuple[AssertionValue, str]:
    value, polarity = assertion.object, assertion.polarity
    if isinstance(value, BooleanValue):
        positive = value.value == (polarity == "positive")
        return BooleanValue(value=True), "positive" if positive else "negative"
    return value, polarity


def _compare_assertions(
    candidate: Assertion, other: Assertion, cardinality: Literal["one", "many"]
) -> _Comparison:
    if candidate.subject != other.subject or candidate.predicate != other.predicate:
        return "separate"
    candidate_value, candidate_polarity = _effective_value(candidate)
    other_value, other_polarity = _effective_value(other)
    same_value = candidate_value == other_value
    cardinality_conflict = (
        cardinality == "one"
        and candidate_polarity == other_polarity == "positive"
        and not same_value
    )
    if not same_value and not cardinality_conflict:
        return "separate"

    conditions = _condition_relation(candidate, other)
    time = _time_relation(candidate, other)
    if conditions == "separate" or time == "separate":
        return "separate"
    if conditions == "uncertain" or time == "uncertain":
        return "uncertain"
    if candidate_polarity != other_polarity or cardinality_conflict:
        return "conflict" if time in {"same", "overlap"} else "uncertain"
    return "same" if time == "same" else "separate"


def _counter_evidence(
    candidate: Assertion,
    other: KnowledgeCandidate,
    evidence: Evidence,
    cardinality: Literal["one", "many"],
) -> Evidence | None:
    candidate_value, candidate_polarity = _effective_value(candidate)
    other_value, other_polarity = _effective_value(other.claim.assertion)
    if candidate_value == other_value and candidate_polarity != other_polarity:
        stance = "contradict" if evidence.stance == "support" else "support"
    elif (
        cardinality == "one"
        and candidate_polarity == other_polarity == "positive"
        and candidate_value != other_value
    ):
        if evidence.stance != "support":
            return None
        stance = "contradict"
    else:
        return None
    return evidence.model_copy(update={"stance": stance})


class PromotionPolicy:
    """Apply the evidence gates agreed for autonomous fact promotion."""

    def __init__(
        self,
        *,
        minimum_sources: int = 2,
        source_sts_threshold: float = 0.75,
        confidence_threshold: float = 0.85,
        conflict_margin: float = 0.10,
    ) -> None:
        self.minimum_sources = minimum_sources
        self.source_sts_threshold = source_sts_threshold
        self.confidence_threshold = confidence_threshold
        self.conflict_margin = conflict_margin

    def evaluate(
        self,
        candidate: KnowledgeCandidate,
        *,
        active_knowledge: KnowledgeGraph,
        incumbent_confidence: float | None = None,
        related_candidates: list[KnowledgeCandidate] | None = None,
        evaluated_at: datetime | None = None,
    ) -> PromotionDecision:
        if candidate.claim.kind != "fact":
            return PromotionDecision(
                action="needs_review",
                confidence=0.0,
                reason="Ontology changes require explicit confirmation.",
            )
        assertion = candidate.claim.assertion
        if assertion.subject not in active_knowledge.entities:
            return PromotionDecision(
                action="needs_review",
                confidence=0.0,
                reason="Candidate subject is not present in the active knowledge graph.",
            )
        relation = active_knowledge.properties.get(assertion.predicate)
        if relation is None:
            return PromotionDecision(
                action="needs_review",
                confidence=0.0,
                reason="Candidate relation is not present in the active ontology.",
            )
        errors = active_knowledge.validate_assertions([assertion])
        if errors:
            return PromotionDecision(
                action="needs_review",
                confidence=0.0,
                reason="Candidate is not comparable to active knowledge: " + "; ".join(errors),
            )

        evaluated_at = evaluated_at or datetime.now(UTC)
        if evaluated_at.tzinfo is None or evaluated_at.utcoffset() is None:
            raise ValueError("evaluated_at must include a timezone")

        counter_evidence: list[Evidence] = []
        uncertain_counter = False
        if related_candidates:
            for other in related_candidates:
                if other.status == "promoted" or other.claim.kind != "fact":
                    continue
                comparison = _compare_assertions(
                    candidate.claim.assertion,
                    other.claim.assertion,
                    relation.cardinality,
                )
                if comparison == "uncertain":
                    uncertain_counter = True
                elif comparison == "conflict":
                    counter_evidence.extend(
                        evidence
                        for item in other.evidence
                        if (
                            evidence := _counter_evidence(
                                candidate.claim.assertion,
                                other,
                                item,
                                relation.cardinality,
                            )
                        ) is not None
                    )

        active_conflict = False
        active_duplicate = False
        active_uncertain = False
        for active_assertion in _active_assertions(active_knowledge):
            comparison = _compare_assertions(
                candidate.claim.assertion, active_assertion, relation.cardinality
            )
            active_conflict |= comparison == "conflict"
            active_duplicate |= comparison == "same"
            active_uncertain |= comparison == "uncertain"

        by_work: dict[
            str, dict[str, tuple[Evidence, float, VerifiedPublicationMetadata]]
        ] = {}
        for item in [*candidate.evidence, *counter_evidence]:
            metadata = item.verified_metadata
            score = item.score_at(evaluated_at)
            if metadata is None or score is None or score < self.source_sts_threshold:
                continue
            work_id = normalize_alias(metadata.canonical_work_id)
            work = by_work.setdefault(work_id, {})
            current = work.get(item.stance)
            rank = (metadata.peer_reviewed is True, score, metadata.version_id)
            if current is None or rank > (
                current[2].peer_reviewed is True,
                current[1],
                current[2].version_id,
            ):
                work[item.stance] = (item, score, metadata)

        if not by_work:
            return PromotionDecision(
                action="needs_review"
                if not isinstance(candidate.claim.assertion.object, BooleanValue)
                else "keep",
                confidence=0.0,
                reason=(
                    "Non-boolean changes require explicit confirmation."
                    if not isinstance(candidate.claim.assertion.object, BooleanValue)
                    else "No complete, independently verified source metadata is available."
                ),
            )

        metadata_by_work = {
            work_id: max(
                entries.values(),
                key=lambda entry: (
                    entry[2].peer_reviewed is True,
                    entry[1],
                    entry[2].version_id,
                ),
            )[2]
            for work_id, entries in by_work.items()
        }
        parents = {work_id: work_id for work_id in by_work}

        def find(work_id: str) -> str:
            while parents[work_id] != work_id:
                parents[work_id] = parents[parents[work_id]]
                work_id = parents[work_id]
            return work_id

        def union(left: str, right: str) -> None:
            left_root, right_root = find(left), find(right)
            if left_root != right_root:
                parents[max(left_root, right_root)] = min(left_root, right_root)

        work_ids = sorted(by_work)
        for index, left_id in enumerate(work_ids):
            left = metadata_by_work[left_id]
            left_authors = {normalize_alias(author) for author in left.authors or []}
            left_origins = {normalize_alias(origin) for origin in left.origin_ids or []}
            for right_id in work_ids[index + 1:]:
                right = metadata_by_work[right_id]
                right_authors = {normalize_alias(author) for author in right.authors or []}
                right_origins = {normalize_alias(origin) for origin in right.origin_ids or []}
                if left_authors & right_authors or left_origins & right_origins:
                    union(left_id, right_id)

        independent: dict[
            str, dict[str, tuple[Evidence, float, VerifiedPublicationMetadata]]
        ] = {}
        for work_id, stances in by_work.items():
            group = independent.setdefault(find(work_id), {})
            for stance, contribution in stances.items():
                current = group.get(stance)
                if current is None or contribution[1] > current[1]:
                    group[stance] = contribution

        supporting = [
            (group_id, *contribution)
            for group_id, stances in independent.items()
            if (contribution := stances.get("support")) is not None
        ]
        contradicting = [
            (group_id, *contribution)
            for group_id, stances in independent.items()
            if (contribution := stances.get("contradict")) is not None
        ]
        confidence = self._combined_confidence([item[2] for item in supporting])
        contradiction_confidence = self._combined_confidence(
            [item[2] for item in contradicting]
        )
        if contradicting and confidence - contradiction_confidence < self.conflict_margin:
            return PromotionDecision(
                action="conflict",
                confidence=confidence,
                reason="Qualifying publications disagree and the confidence margin is unresolved.",
            )
        if active_conflict:
            return PromotionDecision(
                action="conflict",
                confidence=confidence,
                reason="A comparable active assertion conflicts; higher candidate scores cannot replace it.",
            )
        if active_uncertain or uncertain_counter:
            return PromotionDecision(
                action="needs_review",
                confidence=confidence,
                reason="Active knowledge or an open candidate has unclear condition or time comparability.",
            )
        if active_duplicate:
            return PromotionDecision(
                action="keep",
                confidence=confidence,
                reason="The same assertion is already active; evidence updates need review.",
            )
        if not isinstance(candidate.claim.assertion.object, BooleanValue):
            return PromotionDecision(
                action="needs_review",
                confidence=confidence,
                reason="Non-boolean facts require explicit confirmation before promotion.",
            )
        if len(supporting) < self.minimum_sources:
            return PromotionDecision(
                action="keep",
                confidence=confidence,
                reason=f"Need {self.minimum_sources} independent sources above the STS threshold.",
            )
        if not any(item[3].peer_reviewed is True for item in supporting):
            return PromotionDecision(
                action="keep",
                confidence=confidence,
                reason="At least one qualifying source must be verified as peer reviewed.",
            )

        if confidence < self.confidence_threshold:
            return PromotionDecision(
                action="keep",
                confidence=confidence,
                reason="Combined confidence is below the promotion threshold.",
            )
        if (
            incumbent_confidence is not None
            and confidence - incumbent_confidence < self.conflict_margin
        ):
            return PromotionDecision(
                action="conflict",
                confidence=confidence,
                reason="Evidence does not clear the confidence margin over active knowledge.",
            )
        return PromotionDecision(
            action="promote",
            confidence=confidence,
            reason="Independent verified evidence satisfies all automatic promotion gates.",
        )

    @staticmethod
    def _combined_confidence(scores: list[float]) -> float:
        residual_uncertainty = 1.0
        for score in scores:
            residual_uncertainty *= 1.0 - score
        return round(1.0 - residual_uncertainty, 3)


class ScholarPaper(BaseModel):
    """A publication discovered through Scholar, before claim extraction."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    work_id: str
    title: str
    url: str
    snippet: str
    publication_info: str | None = None
    year: int | None = None
    citations: int = 0


class SerperScholarSearch:
    """Google Scholar discovery adapter backed by Serper's Scholar endpoint."""

    endpoint = "https://google.serper.dev/scholar"

    def __init__(self, *, api_key: str, session: object | None = None) -> None:
        if not api_key:
            raise ValueError("SERPER_API_KEY is required for Scholar search")
        self.api_key = api_key
        self.session = session or requests.Session()

    def search(self, query: str, limit: int) -> list[ScholarPaper]:
        response = self.session.post(
            self.endpoint,
            headers={
                "X-API-KEY": self.api_key,
                "Content-Type": "application/json",
            },
            json={"q": query, "num": limit},
            timeout=15,
        )
        response.raise_for_status()

        papers: list[ScholarPaper] = []
        for hit in response.json().get("organic", [])[:limit]:
            title = str(hit.get("title", "")).strip()
            url = str(hit.get("link", "")).strip()
            if not title or not url:
                continue
            papers.append(
                ScholarPaper(
                    work_id=_publication_work_id(title, url),
                    title=title,
                    url=url,
                    snippet=str(hit.get("snippet", "")).strip(),
                    publication_info=hit.get("publicationInfo") or hit.get("publication"),
                    year=_optional_int(hit.get("year")),
                    citations=_optional_int(hit.get("citedBy", hit.get("citations"))) or 0,
                )
            )
        return papers


def _publication_work_id(title: str, url: str) -> str:
    doi = re.search(r"10\.\d{4,9}/[-._;()/:a-z0-9]+", url, flags=re.IGNORECASE)
    if doi:
        return f"doi:{doi.group(0).rstrip('.,;').casefold()}"
    normalized_title = " ".join(title.casefold().split())
    digest = hashlib.sha256(normalized_title.encode("utf-8")).hexdigest()[:20]
    return f"title:{digest}"


def _optional_int(value: object) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


class OpenAIClaimExtractor:
    """Use an LLM only to extract structured claims and paper-local evidence."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        client: object | None = None,
        model: str = "gpt-4o-mini",
    ) -> None:
        if client is None:
            from openai import OpenAI

            key = api_key or os.getenv("OPENAI_API_KEY")
            if not key:
                raise ValueError("OPENAI_API_KEY is required for claim extraction")
            client = OpenAI(api_key=key, timeout=30.0)
        self.client = client
        self.model = model

    def extract(
        self,
        topic: GrowthTopic,
        papers: list[ScholarPaper],
    ) -> list[KnowledgeCandidate]:
        if not papers:
            return []
        paper_payload = [paper.model_dump(mode="json") for paper in papers]
        response = self.client.chat.completions.create(
            model=self.model,
            temperature=0.0,
            max_tokens=2000,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Extract only claims explicitly supported or contradicted by the supplied "
                        "publication snippets. Return JSON with a claims list. Each claim has subject, "
                        "predicate, boolean value, kind (fact/concept/property/rule), and evidence. "
                        "Each evidence item has only paper_index, an exact excerpt, and optional stance "
                        "(support/contradict). Do not extract or invent publication metadata, and do not "
                        "decide whether a claim should be accepted. Use lowercase underscore identifiers."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {"topic": topic.model_dump(mode="json"), "papers": paper_payload},
                        ensure_ascii=False,
                    ),
                },
            ],
        )
        raw = response.choices[0].message.content or "{}"
        raw = re.sub(r"^```(?:json)?", "", raw.strip(), flags=re.IGNORECASE)
        raw = re.sub(r"```$", "", raw.strip()).strip()
        data = json.loads(raw)

        candidates: list[KnowledgeCandidate] = []
        for extracted in data.get("claims", []):
            claim = KnowledgeClaim(
                subject=extracted["subject"],
                predicate=extracted["predicate"],
                value=bool(extracted["value"]),
                domain=topic.domain,
                kind=extracted.get("kind", "fact"),
            )
            evidence: list[Evidence] = []
            for extracted_evidence in extracted.get("evidence", []):
                index = int(extracted_evidence["paper_index"])
                if not 0 <= index < len(papers):
                    continue
                paper = papers[index]
                evidence.append(
                    Evidence(
                        work_id=paper.work_id,
                        title=paper.title,
                        url=paper.url,
                        excerpt=str(extracted_evidence.get("excerpt", paper.snippet))[:500],
                        stance=extracted_evidence.get("stance", "support"),
                    )
                )
            candidates.append(KnowledgeCandidate(claim=claim, evidence=evidence))
        return candidates


class YamlFactPromoter:
    """Promote approved facts into the existing versioned YAML source of truth."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root

    def promote(
        self,
        candidate: KnowledgeCandidate,
        confidence: float,
        *,
        evaluated_at: datetime | None = None,
    ) -> None:
        if candidate.claim.kind != "fact" or not isinstance(
            candidate.claim.assertion.object, BooleanValue
        ):
            raise ValueError("Only boolean facts can be promoted automatically")
        evaluated_at = evaluated_at or datetime.now(UTC)
        supported = [
            (evidence, evidence.verified_metadata, evidence.score_at(evaluated_at))
            for evidence in candidate.evidence
            if evidence.stance == "support" and evidence.verified_metadata is not None
        ]
        supported = [item for item in supported if item[2] is not None]
        if not supported:
            raise ValueError("Promotion requires verified publication metadata")

        entity_path, entities, entity = self._find_entity(candidate)
        source_path = self._source_path(entity_path)
        sources = _read_yaml_list(source_path)
        source_ids = {str(source.get("id")) for source in sources}

        list_name = "hasProperty" if candidate.claim.value else "lacksProperty"
        assertions = entity.setdefault(list_name, [])
        for _evidence, metadata, score in supported:
            assert metadata is not None and score is not None
            source_identity = f"{metadata.canonical_work_id}\x1f{metadata.version_id}"
            source_id = f"source_{hashlib.sha256(source_identity.encode()).hexdigest()[:16]}"
            if source_id not in source_ids:
                source = Source(
                    id=source_id,
                    type="academic_paper" if metadata.peer_reviewed else "preprint",
                    url=metadata.url,
                    title=metadata.title,
                    authors=metadata.authors or [],
                    venue=metadata.venue,
                    publish_date=metadata.published_date or "",
                    retrieved_date=metadata.verified_at.date().isoformat(),
                    version=metadata.version_id,
                    metrics=SourceMetrics(
                        citations=metadata.citations or 0,
                        impact_factor=metadata.impact_factor or 0.0,
                        peer_reviewed=metadata.peer_reviewed,
                    ),
                )
                sources.append(source.model_dump(mode="json", exclude_defaults=True))
                source_ids.add(source_id)
            if not any(
                assertion.get("property") == candidate.claim.predicate
                and assertion.get("source_ref") == source_id
                and assertion.get("source_version") == metadata.version_id
                for assertion in assertions
            ):
                assertions.append(
                    {
                        "property": candidate.claim.predicate,
                        "source_ref": source_id,
                        "source_version": metadata.version_id,
                        "sts_cache": score,
                    }
                )

        _write_yaml_list(source_path, sources)
        _write_yaml_list(entity_path, entities)

    def _find_entity(
        self, candidate: KnowledgeCandidate
    ) -> tuple[Path, list[dict], dict]:
        preferred = self.project_root / "datasets" / candidate.claim.domain / "entities.yaml"
        candidates = [preferred]
        candidates.extend(sorted((self.project_root / "facts").glob("*.yaml")))
        datasets = self.project_root / "datasets"
        if datasets.exists():
            candidates.extend(sorted(datasets.glob("*/entities.yaml")))

        seen: set[Path] = set()
        for path in candidates:
            if path in seen or not path.exists():
                continue
            seen.add(path)
            entities = _read_yaml_list(path)
            for entity in entities:
                if entity.get("id") == candidate.claim.subject:
                    return path, entities, entity
        raise ValueError(f"Unknown entity {candidate.claim.subject!r}; schema changes require review")

    def _source_path(self, entity_path: Path) -> Path:
        datasets = self.project_root / "datasets"
        if datasets in entity_path.parents:
            return entity_path.with_name("sources.yaml")
        return self.project_root / "ontology" / "sources.yaml"


def _read_yaml_list(path: Path) -> list[dict]:
    if not path.exists():
        return []
    value = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    if not isinstance(value, list):
        raise ValueError(f"{path}: expected a top-level YAML list")
    return value


def _write_yaml_list(path: Path, value: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".yaml.tmp")
    temporary.write_text(
        yaml.safe_dump(value, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    temporary.replace(path)


class GrowthTopic(BaseModel):
    """A research query assigned to a knowledge domain."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    query: str
    domain: str


class GrowthConfig(BaseModel):
    """Safety boundaries and per-run budgets for autonomous growth."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: Literal["bounded", "open"] = "bounded"
    allowed_domains: set[str] = Field(default_factory=set)
    max_queries: int = Field(default=10, ge=1)
    max_papers: int = Field(default=20, ge=1)
    max_promotions: int = Field(default=5, ge=0)
    dry_run: bool = False
    minimum_sources: int = Field(default=2, ge=2)
    source_sts_threshold: float = Field(default=0.75, ge=0.0, le=1.0)
    confidence_threshold: float = Field(default=0.85, ge=0.0, le=1.0)
    conflict_margin: float = Field(default=0.10, ge=0.0, le=1.0)


class GrowthReport(BaseModel):
    """Structured, machine-readable outcome of one autonomous run."""

    evaluated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    queries: int = 0
    papers: int = 0
    candidates: int = 0
    promotions: int = 0
    planned_promotions: int = 0
    skipped_topics: list[str] = Field(default_factory=list)


class ScholarSearch(Protocol):
    def search(self, query: str, limit: int) -> list[ScholarPaper]: ...


class ClaimExtractor(Protocol):
    def extract(
        self, topic: GrowthTopic, papers: list[ScholarPaper]
    ) -> list[KnowledgeCandidate]: ...


class CandidatePromoter(Protocol):
    def promote(
        self, candidate: KnowledgeCandidate, confidence: float, *, evaluated_at: datetime
    ) -> None: ...


class GrowthService:
    """Orchestrate discovery while keeping mutation behind explicit gates."""

    def __init__(
        self,
        *,
        search: ScholarSearch,
        extractor: ClaimExtractor,
        repository: CandidateRepository,
        promoter: CandidatePromoter,
        policy: PromotionPolicy,
        active_knowledge: Callable[[], KnowledgeGraph],
    ) -> None:
        self.search = search
        self.extractor = extractor
        self.repository = repository
        self.promoter = promoter
        self.policy = policy
        self.active_knowledge = active_knowledge

    def run(self, topics: list[GrowthTopic], config: GrowthConfig) -> GrowthReport:
        report = GrowthReport()
        for topic in topics:
            if config.mode == "bounded" and topic.domain not in config.allowed_domains:
                report.skipped_topics.append(topic.query)
                continue
            if report.queries >= config.max_queries or report.papers >= config.max_papers:
                break

            paper_budget = config.max_papers - report.papers
            papers = self.search.search(topic.query, paper_budget)[:paper_budget]
            report.queries += 1
            report.papers += len(papers)

            for candidate in self.extractor.extract(topic, papers):
                report.candidates += 1
                candidate = (
                    self.repository.merge(candidate)
                    if config.dry_run
                    else self.repository.save(candidate)
                )
                decision = self.policy.evaluate(
                    candidate,
                    related_candidates=self.repository.related_candidates(candidate),
                    active_knowledge=self.active_knowledge(),
                    evaluated_at=report.evaluated_at,
                )
                promotion_slots_used = report.promotions + report.planned_promotions
                if decision.action == "promote" and promotion_slots_used < config.max_promotions:
                    if config.dry_run:
                        report.planned_promotions += 1
                        continue
                    self.promoter.promote(
                        candidate, decision.confidence, evaluated_at=report.evaluated_at
                    )
                    candidate.status = "promoted"
                    report.promotions += 1
                elif decision.action == "needs_review":
                    candidate.status = "needs_review"
                elif decision.action == "conflict":
                    candidate.status = "conflict"
                if not config.dry_run and candidate.status != "pending":
                    self.repository.save(candidate)

        return report


def load_growth_config(path: Path) -> GrowthConfig:
    """Load the switchable growth mode and safety budgets from YAML."""
    if not path.exists():
        return GrowthConfig()
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return GrowthConfig.model_validate(raw)


def _argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Grow Logos knowledge from linked Google Scholar publications."
    )
    parser.add_argument("--topic", action="append", required=True, help="Scholar query; repeatable")
    parser.add_argument("--domain", required=True, help="Domain assigned to all supplied topics")
    parser.add_argument("--config", type=Path, default=None, help="Growth YAML configuration")
    parser.add_argument("--mode", choices=("bounded", "open"), default=None)
    parser.add_argument("--allowed-domain", action="append", default=None)
    parser.add_argument("--max-queries", type=int, default=None)
    parser.add_argument("--max-papers", type=int, default=None)
    parser.add_argument("--max-promotions", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _argument_parser()
    args = parser.parse_args(argv)
    project_root = Path(__file__).resolve().parent.parent
    config_path = args.config or project_root / "growth.yaml"
    base = load_growth_config(config_path).model_dump(mode="python")
    overrides = {
        "mode": args.mode,
        "allowed_domains": set(args.allowed_domain) if args.allowed_domain is not None else None,
        "max_queries": args.max_queries,
        "max_papers": args.max_papers,
        "max_promotions": args.max_promotions,
        "dry_run": args.dry_run,
    }
    base.update({key: value for key, value in overrides.items() if value is not None})
    config = GrowthConfig.model_validate(base)

    serper_key = os.getenv("SERPER_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")
    if not serper_key:
        parser.error("SERPER_API_KEY is required")
    if not openai_key:
        parser.error("OPENAI_API_KEY is required")

    service = GrowthService(
        search=SerperScholarSearch(api_key=serper_key),
        extractor=OpenAIClaimExtractor(api_key=openai_key),
        repository=CandidateRepository(project_root / "candidates"),
        promoter=YamlFactPromoter(project_root),
        policy=PromotionPolicy(
            minimum_sources=config.minimum_sources,
            source_sts_threshold=config.source_sts_threshold,
            confidence_threshold=config.confidence_threshold,
            conflict_margin=config.conflict_margin,
        ),
        active_knowledge=lambda: load_kg(project_root),
    )
    topics = [GrowthTopic(query=query, domain=args.domain) for query in args.topic]
    report = service.run(topics, config)
    print(report.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

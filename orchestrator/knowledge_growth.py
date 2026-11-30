"""Auditable staging for autonomously discovered knowledge."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

import requests
import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    field_validator,
    model_validator,
)

from m3.loader import load_kg
from m3.reputation import SourceEvaluator
from m3.schema import (
    Assertion,
    AssertionCondition,
    AssertionRevision,
    AssertionValue,
    BooleanValue,
    Concept,
    DateBoundary,
    DefeasibleRule,
    Entity,
    EvidenceReference,
    IntervalValidity,
    KnowledgeGraph,
    Property,
    Source,
    SourceMetrics,
    TimelessValidity,
    UnspecifiedValidity,
    normalize_alias,
    source_version_id,
)

from .context_workspace import ContextWorkspace
from .incentives import ContributionEvent, RewardLedger, RewardPolicy
from .publications import PublicationDocument, prioritize_open_access_papers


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
    document_id: str | None = None
    context_id: str | None = None
    passage_start: StrictInt | None = Field(default=None, ge=0)
    passage_end: StrictInt | None = Field(default=None, ge=0)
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
    def validate_passage_location(self) -> Evidence:
        if (self.passage_start is None) != (self.passage_end is None):
            raise ValueError("passage_start and passage_end must be supplied together")
        if self.passage_start is not None and self.passage_end <= self.passage_start:
            raise ValueError("passage_end must follow passage_start")
        return self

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
    depends_on: list[str] = Field(default_factory=list)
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

    def list_candidates(self, *, status: str | None = None) -> list[KnowledgeCandidate]:
        if not self.root.exists():
            return []
        items = [
            KnowledgeCandidate.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
            for path in sorted(self.root.glob("*.yaml"))
        ]
        if status is not None:
            items = [item for item in items if item.status == status]
        return items

    def list_decision_batches(self) -> list[DecisionBatch]:
        batch_dir = self.root / "decision_batches"
        if not batch_dir.exists():
            return []
        return [
            DecisionBatch.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
            for path in sorted(batch_dir.glob("*.yaml"))
        ]

    def set_status(
        self,
        candidate_id: str,
        status: Literal["pending", "promoted", "needs_review", "conflict"],
    ) -> KnowledgeCandidate:
        candidate = self.get(candidate_id)
        if candidate.status == status:
            return candidate
        return self.save(candidate.model_copy(update={"status": status}))

    def save_decision_batch(self, batch: DecisionBatch) -> DecisionBatch:
        return self._save_audit_record("decision_batches", batch.id, batch)

    def get_decision_batch(self, batch_id: str) -> DecisionBatch:
        return self._get_audit_record("decision_batches", batch_id, DecisionBatch)

    def save_review_decision(self, review: ReviewDecision) -> ReviewDecision:
        return self._save_audit_record("review_decisions", review.id, review)

    def get_review_decision(self, review_id: str) -> ReviewDecision:
        return self._get_audit_record("review_decisions", review_id, ReviewDecision)

    def _save_audit_record(self, directory: str, record_id: str, record: BaseModel):
        path = self.root / directory / f"{record_id}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".yaml.tmp")
        temporary.write_text(
            yaml.safe_dump(record.model_dump(mode="json"), sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )
        temporary.replace(path)
        return record

    def _get_audit_record(self, directory: str, record_id: str, model: type[BaseModel]):
        path = self.root / directory / f"{record_id}.yaml"
        return model.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))

    def record_research_attempt(self, key: str, record: dict[str, object]) -> None:
        attempts = self.root / "research_attempts.yaml"
        current = yaml.safe_load(attempts.read_text(encoding="utf-8")) if attempts.exists() else []
        if not isinstance(current, list):
            raise ValueError("research_attempts.yaml must contain a list")
        if any(item.get("key") == key for item in current if isinstance(item, dict)):
            return
        current.append({"key": key, **record})
        attempts.parent.mkdir(parents=True, exist_ok=True)
        temporary = attempts.with_suffix(".yaml.tmp")
        temporary.write_text(
            yaml.safe_dump(current, sort_keys=False, allow_unicode=True), encoding="utf-8"
        )
        temporary.replace(attempts)

    def research_attempt_keys(self) -> set[str]:
        attempts = self.root / "research_attempts.yaml"
        if not attempts.exists():
            return set()
        current = yaml.safe_load(attempts.read_text(encoding="utf-8")) or []
        if not isinstance(current, list):
            return set()
        return {item["key"] for item in current if isinstance(item, dict) and isinstance(item.get("key"), str)}


class PromotionDecision(BaseModel):
    """Deterministic result of evaluating a staged candidate."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    action: Literal["promote", "keep", "needs_review", "conflict"]
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str
    context_id: str | None = None


def _validate_staged_identifier(value: str, field_name: str) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9_]*", value):
        raise ValueError(
            f"{field_name}={value!r} must match lowercase identifier syntax"
        )
    return value


class EntityProposal(BaseModel):
    """A new entity that may only be published together with its dependent facts."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    label: str
    concept_ids: list[str] = Field(min_length=1)
    aliases: list[str] = Field(default_factory=list)
    external_ids: dict[str, str] = Field(default_factory=dict)
    description: str | None = None

    @field_validator("id")
    @classmethod
    def _id_is_safe(cls, value: str) -> str:
        return _validate_staged_identifier(value, "EntityProposal.id")

    @field_validator("concept_ids")
    @classmethod
    def _concept_ids_are_safe_and_unique(cls, values: list[str]) -> list[str]:
        for value in values:
            _validate_staged_identifier(value, "EntityProposal.concept_ids[*]")
        if len(values) != len(set(values)):
            raise ValueError("EntityProposal.concept_ids must be unique")
        return values

    @field_validator("label")
    @classmethod
    def _label_is_nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("EntityProposal.label must not be empty")
        return value.strip()


class OntologyProposal(BaseModel):
    """A separately reviewable concept, relation, or rule proposal."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    kind: Literal["concept", "property", "rule"]
    domain: str
    payload: dict[str, object]

    @field_validator("id")
    @classmethod
    def _id_is_safe(cls, value: str) -> str:
        return _validate_staged_identifier(value, "OntologyProposal.id")

    @field_validator("domain")
    @classmethod
    def _domain_is_nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("OntologyProposal.domain must not be empty")
        return value.strip()

    @field_validator("payload")
    @classmethod
    def _payload_is_nonempty(cls, value: dict[str, object]) -> dict[str, object]:
        if not value:
            raise ValueError("OntologyProposal.payload must not be empty")
        return value


class DecisionBatch(BaseModel):
    """Auditable unit of entity, fact, and ontology decisions."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = ""
    candidate_ids: list[str] = Field(default_factory=list)
    entity_proposals: list[EntityProposal] = Field(default_factory=list)
    ontology_proposals: list[OntologyProposal] = Field(default_factory=list)
    reason: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("reason")
    @classmethod
    def _reason_is_nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("DecisionBatch.reason must not be empty")
        return value.strip()

    @field_validator("created_at")
    @classmethod
    def _created_at_is_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("DecisionBatch.created_at must include a timezone")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def _validate_ids_and_assign_id(self) -> DecisionBatch:
        if not self.candidate_ids and not self.entity_proposals and not self.ontology_proposals:
            raise ValueError("DecisionBatch must contain a candidate or proposal")
        if len(self.candidate_ids) != len(set(self.candidate_ids)):
            raise ValueError("DecisionBatch.candidate_ids must be unique")
        proposal_ids = [item.id for item in self.entity_proposals]
        if len(proposal_ids) != len(set(proposal_ids)):
            raise ValueError("DecisionBatch entity proposal ids must be unique")
        ontology_ids = [item.id for item in self.ontology_proposals]
        if len(ontology_ids) != len(set(ontology_ids)):
            raise ValueError("DecisionBatch ontology proposal ids must be unique")
        identity = {
            "candidate_ids": sorted(self.candidate_ids),
            "entity_proposals": [item.model_dump(mode="json") for item in self.entity_proposals],
            "ontology_proposals": [item.model_dump(mode="json") for item in self.ontology_proposals],
            "reason": self.reason,
        }
        expected = "batch_" + hashlib.sha256(
            json.dumps(identity, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()[:24]
        if self.id and self.id != expected:
            raise ValueError("DecisionBatch.id does not match its content")
        object.__setattr__(self, "id", expected)
        return self

    @classmethod
    def from_candidates(
        cls,
        candidates: list[KnowledgeCandidate],
        *,
        entity_proposals: list[EntityProposal] | None = None,
        ontology_proposals: list[OntologyProposal] | None = None,
        reason: str,
        created_at: datetime | None = None,
    ) -> DecisionBatch:
        return cls(
            candidate_ids=[candidate.id for candidate in candidates],
            entity_proposals=entity_proposals or [],
            ontology_proposals=ontology_proposals or [],
            reason=reason,
            created_at=created_at or datetime.now(UTC),
        )

    def validate_dependencies(
        self,
        candidates: list[KnowledgeCandidate],
        active_knowledge: KnowledgeGraph,
    ) -> list[str]:
        """Validate all references before a batch can receive a review decision."""
        errors: list[str] = []
        by_id = {candidate.id: candidate for candidate in candidates}
        missing = sorted(set(self.candidate_ids) - set(by_id))
        errors.extend(f"unknown candidate reference {candidate_id!r}" for candidate_id in missing)
        if len(by_id) != len(candidates):
            errors.append("candidate references must be unique")

        staged = active_knowledge.model_copy(deep=True)
        ontology_ids = {proposal.id for proposal in self.ontology_proposals}
        for proposal in self.ontology_proposals:
            try:
                if proposal.kind == "concept":
                    if proposal.id in active_knowledge.concepts:
                        errors.append(f"concept {proposal.id!r} already exists in active knowledge")
                    else:
                        staged.concepts[proposal.id] = Concept.model_validate(
                            {"id": proposal.id, **proposal.payload}
                        )
                elif proposal.kind == "property":
                    if proposal.id in active_knowledge.properties:
                        errors.append(f"property {proposal.id!r} already exists in active knowledge")
                    else:
                        staged.properties[proposal.id] = Property.model_validate(
                            {"id": proposal.id, **proposal.payload}
                        )
                elif proposal.kind == "rule":
                    if proposal.id in active_knowledge.rules:
                        errors.append(f"rule {proposal.id!r} already exists in active knowledge")
                    else:
                        staged.rules[proposal.id] = DefeasibleRule.model_validate(
                            {"id": proposal.id, **proposal.payload}
                        )
            except Exception as exc:
                errors.append(f"ontology proposal {proposal.id!r} is invalid: {exc}")

        proposed_ids = {proposal.id for proposal in self.entity_proposals}
        for proposal in self.entity_proposals:
            if proposal.id in active_knowledge.entities:
                errors.append(f"entity {proposal.id!r} already exists in active knowledge")
            for concept_id in proposal.concept_ids:
                if concept_id not in staged.concepts:
                    errors.append(
                        f"entity {proposal.id!r} references unknown concept {concept_id!r}"
                    )

        for proposal in self.entity_proposals:
            if proposal.id in staged.entities or any(
                concept_id not in staged.concepts for concept_id in proposal.concept_ids
            ):
                continue
            staged.entities[proposal.id] = Entity(
                id=proposal.id,
                labels=[proposal.label, *proposal.aliases],
                instanceOf=proposal.concept_ids[0],
                types=proposal.concept_ids[1:],
                external_ids=proposal.external_ids,
                description=proposal.description,
            )

        batch_ids = set(self.candidate_ids) | proposed_ids | ontology_ids
        for candidate_id in self.candidate_ids:
            candidate = by_id.get(candidate_id)
            if candidate is None:
                continue
            missing_dependencies = sorted(set(candidate.depends_on) - batch_ids)
            errors.extend(
                f"candidate {candidate.id!r} has unknown dependency {dependency!r}"
                for dependency in missing_dependencies
            )
            if candidate.claim.kind != "fact":
                if candidate.id not in ontology_ids:
                    errors.append(
                        f"candidate {candidate.id!r} requires an explicit ontology proposal"
                    )
                continue
            assertion = candidate.claim.assertion
            errors.extend(staged.validate_assertions([assertion]))
        if self.ontology_proposals or self.entity_proposals:
            errors.extend(staged.validate_references())
        return list(dict.fromkeys(errors))


class ReviewDecision(BaseModel):
    """A human decision that is required for exceptional or destructive changes."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = ""
    batch_id: str
    decision: Literal["conflict", "replacement", "retraction", "ontology_change"]
    approved: StrictBool
    reviewer: str
    reason: str
    candidate_ids: list[str] = Field(default_factory=list)
    assertion_ids: list[str] = Field(default_factory=list)
    ontology_ids: list[str] = Field(default_factory=list)
    recorded_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("batch_id")
    @classmethod
    def _batch_id_is_safe(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("ReviewDecision.batch_id must not be empty")
        return value

    @field_validator("reviewer", "reason")
    @classmethod
    def _text_is_nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("ReviewDecision audit fields must not be empty")
        return value.strip()

    @field_validator("recorded_at")
    @classmethod
    def _recorded_at_is_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("ReviewDecision.recorded_at must include a timezone")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def _validate_targets_and_assign_id(self) -> ReviewDecision:
        target_sets = (self.candidate_ids, self.assertion_ids, self.ontology_ids)
        for values in target_sets:
            if len(values) != len(set(values)):
                raise ValueError("ReviewDecision target references must be unique")
        if not any(target_sets):
            raise ValueError("ReviewDecision must name at least one target")
        required = {
            "conflict": self.candidate_ids,
            "replacement": [*self.candidate_ids, *self.assertion_ids],
            "retraction": self.assertion_ids,
            "ontology_change": self.ontology_ids or self.candidate_ids,
        }[self.decision]
        if not required:
            raise ValueError(f"{self.decision} review has no suitable target")
        identity = self.model_dump(mode="json", exclude={"id"})
        expected = "review_" + hashlib.sha256(
            json.dumps(identity, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()[:24]
        if self.id and self.id != expected:
            raise ValueError("ReviewDecision.id does not match its content")
        object.__setattr__(self, "id", expected)
        return self

    def validate_for(self, batch: DecisionBatch) -> list[str]:
        errors: list[str] = []
        if self.batch_id != batch.id:
            errors.append("review decision references a different decision batch")
        candidate_ids = set(batch.candidate_ids)
        ontology_ids = {proposal.id for proposal in batch.ontology_proposals}
        if set(self.candidate_ids) - candidate_ids:
            errors.append("review decision references candidates outside the batch")
        if set(self.ontology_ids) - ontology_ids:
            errors.append("review decision references ontology proposals outside the batch")
        return errors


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
        context_workspace: object | None = None,
    ) -> PromotionDecision:
        decision = self._evaluate(
            candidate,
            active_knowledge=active_knowledge,
            incumbent_confidence=incumbent_confidence,
            related_candidates=related_candidates,
            evaluated_at=evaluated_at,
        )
        if context_workspace is None:
            return decision
        return decision.model_copy(update={"context_id": getattr(context_workspace, "id", None)})

    def _evaluate(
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


class DecisionBatchService:
    """Validate and persist reviewable batches without inventing replacement facts."""

    def __init__(
        self,
        *,
        repository: CandidateRepository,
        active_knowledge: Callable[[], KnowledgeGraph],
        policy: PromotionPolicy | None = None,
        project_root: Path | None = None,
        stage_builder: Callable[..., object] | None = None,
        publisher_factory: Callable[..., object] | None = None,
    ) -> None:
        self.repository = repository
        self.active_knowledge = active_knowledge
        self.policy = policy or PromotionPolicy()
        self.project_root = project_root.resolve() if project_root is not None else None
        self._stage_builder = stage_builder
        self._publisher_factory = publisher_factory

    def list_pending_candidates(
        self, *, status: str | None = "needs_review"
    ) -> list[KnowledgeCandidate]:
        return self.repository.list_candidates(status=status)

    def list_batches(self) -> list[DecisionBatch]:
        return self.repository.list_decision_batches()

    def validate(self, batch: DecisionBatch) -> list[KnowledgeCandidate]:
        try:
            candidates = [self.repository.get(candidate_id) for candidate_id in batch.candidate_ids]
        except FileNotFoundError as exc:
            raise ValueError(f"Decision batch references a missing candidate: {exc}") from exc
        errors = batch.validate_dependencies(candidates, self.active_knowledge())
        if errors:
            raise ValueError("Invalid decision batch:\n" + "\n".join(f"  - {error}" for error in errors))
        return candidates

    def stage(self, batch: DecisionBatch) -> DecisionBatch:
        self.validate(batch)
        return self.repository.save_decision_batch(batch)

    def record_review(
        self, batch: DecisionBatch, review: ReviewDecision
    ) -> ReviewDecision:
        candidates = self.validate(batch)
        errors = review.validate_for(batch)
        if errors:
            raise ValueError("Invalid review decision:\n" + "\n".join(f"  - {error}" for error in errors))
        self.repository.save_decision_batch(batch)
        saved = self.repository.save_review_decision(review)
        if review.approved and review.decision == "conflict":
            for candidate in candidates:
                if candidate.id in review.candidate_ids:
                    self.repository.save(candidate.model_copy(update={"status": "conflict"}))
        return saved

    def approve_and_publish(
        self,
        batch: DecisionBatch,
        review: ReviewDecision,
        *,
        project_root: Path | None = None,
        evaluated_at: datetime | None = None,
    ) -> dict[str, object]:
        """Validate, explicitly approve, and atomically publish a staged batch."""
        if not review.approved:
            raise ValueError("ReviewDecision must be explicitly approved (approved=True) before publication")
        candidates = self.validate(batch)
        errors = review.validate_for(batch)
        if errors:
            raise ValueError("Invalid review decision:\n" + "\n".join(f"  - {error}" for error in errors))
        if batch.ontology_proposals and not (
            {proposal.id for proposal in batch.ontology_proposals} <= set(review.ontology_ids)
        ):
            raise ValueError(
                "ReviewDecision must explicitly cover all ontology proposals in the batch"
            )
        if review.decision == "conflict":
            saved = self.record_review(batch, review)
            return {
                "applied": False,
                "batch_id": batch.id,
                "review_id": saved.id,
                "status": "conflict",
                "published_version": None,
                "promoted_candidate_ids": [],
            }
        if review.decision == "retraction":
            raise ValueError("Retraction execution is not supported through approve_and_publish")
        if batch.candidate_ids and not (set(batch.candidate_ids) <= set(review.candidate_ids)):
            raise ValueError(
                "ReviewDecision must explicitly include all candidates in the batch"
            )

        target_root = (
            project_root
            or self.project_root
            or self.repository.root.resolve().parent
        ).resolve()
        evaluated_at = evaluated_at or datetime.now(UTC)

        use_staged = (
            self._stage_builder is not None
            or self._publisher_factory is not None
            or (target_root / "ontology").exists()
        )
        candidate_statuses = {candidate.id: "promoted" for candidate in candidates}
        published_fingerprint: str | None = None

        if use_staged:
            from m3.build import _SOURCE_DIRS, stage_build
            from m3.publisher import Publisher

            stage_builder = self._stage_builder or stage_build
            publisher_factory = self._publisher_factory or Publisher
            with tempfile.TemporaryDirectory(prefix="logos-review-") as directory:
                source_root = Path(directory)
                for source_dir in _SOURCE_DIRS:
                    source = target_root / source_dir
                    if source.exists():
                        shutil.copytree(source, source_root / source_dir)
                _apply_batch_files(source_root, batch, candidates, review, evaluated_at)
                load_kg(source_root)
                artifacts = stage_builder(target_root, source_root=source_root)
                self.repository.save_decision_batch(batch)
                self.repository.save_review_decision(review)
                publication = publisher_factory(target_root).publish(
                    artifacts,
                    candidate_statuses=candidate_statuses,
                    status_updater=self.repository.set_status,
                )
                published_fingerprint = getattr(publication, "fingerprint", None) or getattr(
                    artifacts, "fingerprint", None
                )
        else:
            _apply_batch_files(target_root, batch, candidates, review, evaluated_at)
            load_kg(target_root)
            self.repository.save_decision_batch(batch)
            self.repository.save_review_decision(review)
            for candidate_id in candidate_statuses:
                self.repository.set_status(candidate_id, "promoted")

        return {
            "applied": True,
            "batch_id": batch.id,
            "review_id": review.id,
            "status": "published",
            "published_version": published_fingerprint,
            "promoted_candidate_ids": [candidate.id for candidate in candidates],
            "entity_ids": [proposal.id for proposal in batch.entity_proposals],
            "ontology_ids": [proposal.id for proposal in batch.ontology_proposals],
        }

    def recheck_after_source_withdrawal(
        self,
        candidate: KnowledgeCandidate,
        withdrawn_evidence_ids: set[str],
        *,
        related_candidates: list[KnowledgeCandidate] | None = None,
        evaluated_at: datetime | None = None,
    ) -> PromotionDecision:
        """Re-evaluate remaining evidence; withdrawal never creates a negative claim."""
        remaining = [item for item in candidate.evidence if item.id not in withdrawn_evidence_ids]
        revised = candidate.model_copy(update={"evidence": remaining})
        return self.policy.evaluate(
            revised,
            active_knowledge=self.active_knowledge(),
            related_candidates=related_candidates,
            evaluated_at=evaluated_at,
        )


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
    document: PublicationDocument | None = None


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


class ExtractedEvidence(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    paper_index: StrictInt = Field(ge=0)
    excerpt: str
    passage_start: StrictInt | None = Field(default=None, ge=0)
    passage_end: StrictInt | None = Field(default=None, ge=0)
    stance: Literal["support", "contradict"] = "support"

    @field_validator("excerpt")
    @classmethod
    def _excerpt_is_nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("extracted evidence excerpt must not be empty")
        return value

    @model_validator(mode="after")
    def _passage_bounds_match(self) -> ExtractedEvidence:
        if (self.passage_start is None) != (self.passage_end is None):
            raise ValueError("passage_start and passage_end must be supplied together")
        if self.passage_start is not None and self.passage_end <= self.passage_start:
            raise ValueError("passage_end must follow passage_start")
        return self


class ExtractedClaim(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    subject: str
    predicate: str
    value: StrictBool
    kind: Literal["fact", "concept", "property", "rule"] = "fact"
    evidence: list[ExtractedEvidence] = Field(default_factory=list)

    @field_validator("subject", "predicate")
    @classmethod
    def _identifier_is_nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("extracted identifiers must not be empty")
        return value.strip()


class ExtractedClaims(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    claims: list[ExtractedClaim] = Field(default_factory=list)


class OpenAIClaimExtractor:
    """Use an LLM only to extract structured claims and paper-local evidence."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        client: object | None = None,
        model: str = "gpt-4o-mini",
        grounder: object | None = None,
    ) -> None:
        if client is None:
            from openai import OpenAI

            key = api_key or os.getenv("OPENAI_API_KEY")
            if not key:
                raise ValueError("OPENAI_API_KEY is required for claim extraction")
            client = OpenAI(api_key=key, timeout=30.0)
        self.client = client
        self.model = model
        self.grounder = grounder

    def extract(
        self,
        topic: GrowthTopic,
        papers: list[ScholarPaper],
        *,
        kg_context: list[dict[str, object]] | None = None,
        context_workspace: ContextWorkspace | None = None,
    ) -> list[KnowledgeCandidate]:
        if not papers:
            return []
        paper_payload = []
        for paper in papers:
            payload = paper.model_dump(mode="json", exclude={"document"})
            payload["text"] = paper.document.text if paper.document is not None else paper.snippet
            payload["document_id"] = paper.document.document_id if paper.document is not None else None
            paper_payload.append(payload)
        completion_options = (
            {"max_completion_tokens": 2000}
            if self.model.startswith("gpt-5")
            else {"max_tokens": 2000, "temperature": 0.0}
        )
        response_format = {
            "type": "json_schema",
            "json_schema": {
                "name": "logos_claim_extraction",
                "strict": True,
                "schema": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "claims": {
                            "type": "array",
                            "maxItems": 5,
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "subject": {"type": "string"},
                                    "predicate": {"type": "string"},
                                    "value": {"type": "boolean"},
                                    "kind": {
                                        "type": "string",
                                        "enum": ["fact", "concept", "property", "rule"],
                                    },
                                    "evidence": {
                                        "type": "array",
                                        "items": {
                                            "type": "object",
                                            "additionalProperties": False,
                                            "properties": {
                                                "paper_index": {"type": "integer"},
                                                "excerpt": {"type": "string"},
                                                "passage_start": {"type": "integer", "minimum": 0},
                                                "passage_end": {"type": "integer", "minimum": 1},
                                                "stance": {
                                                    "type": "string",
                                                    "enum": ["support", "contradict"],
                                                },
                                            },
                                            "required": [
                                                "paper_index",
                                                "excerpt",
                                                "passage_start",
                                                "passage_end",
                                                "stance",
                                            ],
                                        },
                                    },
                                },
                                "required": ["subject", "predicate", "value", "kind", "evidence"],
                            },
                        }
                    },
                    "required": ["claims"],
                },
            },
        }
        response = self.client.chat.completions.create(
            model=self.model,
            **completion_options,
            response_format=response_format,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Extract at most five claims explicitly supported or contradicted by the supplied "
                        "publication text. The response schema is mandatory: every claim MUST contain "
                        "subject, predicate, boolean value, kind and evidence; every evidence item MUST "
                        "contain paper_index, excerpt, passage_start, passage_end and stance. The offsets "
                        "are character positions into the supplied document text; use them even when the "
                        "model's copied excerpt has whitespace differences. Use the exact key names value "
                        "and excerpt; "
                        "never use exact_excerpt, polarity or inferred truth fields. If no safe boolean claim "
                        "exists, return an empty claims array. Do not extract or invent publication metadata, "
                        "and do not decide whether a claim should be accepted. Use lowercase underscore identifiers."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "topic": topic.model_dump(mode="json"),
                            "papers": paper_payload,
                            "kg_context": kg_context or [],
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
        )
        raw = response.choices[0].message.content or "{}"
        raw = re.sub(r"^```(?:json)?", "", raw.strip(), flags=re.IGNORECASE)
        raw = re.sub(r"```$", "", raw.strip()).strip()
        try:
            extracted_claims = ExtractedClaims.model_validate(json.loads(raw))
        except Exception as exc:
            raise ValueError(f"LLM extraction output is invalid: {exc}") from exc

        candidates: list[KnowledgeCandidate] = []
        for extracted in extracted_claims.claims:
            subject = extracted.subject
            predicate = extracted.predicate
            if self.grounder is not None:
                from m1.grounder import GrounderConfig

                def resolve(surface: str, node_type: str) -> str | None:
                    variants = [surface, surface.replace("_", " "), surface.replace("_", "")]
                    for variant in dict.fromkeys(variants):
                        if context_workspace is None:
                            term = self.grounder.ground(
                                variant,
                                GrounderConfig(node_type_filter=node_type),
                                context=kg_context or [],
                            )
                        else:
                            term = self.grounder.ground(
                                variant,
                                GrounderConfig(node_type_filter=node_type),
                                context=kg_context or [],
                                context_workspace=context_workspace,
                            )
                        if term.symbol_id is not None:
                            return term.symbol_id
                    return None

                resolved_subject = resolve(subject, "entity")
                resolved_predicate = resolve(predicate, "property")
                subject = resolved_subject or re.sub(
                    r"[^a-z0-9]+", "_", subject.casefold()
                ).strip("_")
                predicate = resolved_predicate or re.sub(
                    r"[^a-z0-9]+", "_", predicate.casefold()
                ).strip("_")
                if (
                    not subject
                    or not predicate
                    or not re.fullmatch(r"[a-z][a-z0-9_]*", subject)
                    or not re.fullmatch(r"[a-z][a-z0-9_]*", predicate)
                ):
                    # Keep malformed identity proposals out without discarding valid claims.
                    continue
            claim = KnowledgeClaim(
                subject=subject,
                predicate=predicate,
                value=extracted.value,
                domain=topic.domain,
                kind=extracted.kind,
            )
            evidence: list[Evidence] = []
            for extracted_evidence in extracted.evidence:
                index = extracted_evidence.paper_index
                if not 0 <= index < len(papers):
                    raise ValueError(f"LLM evidence references invalid paper index {index}")
                paper = papers[index]
                excerpt = extracted_evidence.excerpt[:500]
                document_id = None
                passage_start = None
                passage_end = None
                if paper.document is not None:
                    if extracted_evidence.passage_start is not None:
                        passage_start = extracted_evidence.passage_start
                        passage_end = extracted_evidence.passage_end
                        assert passage_end is not None
                        if passage_end > len(paper.document.text):
                            raise ValueError(
                                f"LLM evidence offsets exceed document {paper.document.document_id}"
                            )
                        # Use the source text at the validated offsets, never a paraphrase.
                        excerpt = paper.document.text[passage_start:passage_end]
                    else:
                        passage_start = paper.document.text.find(excerpt)
                        if passage_start < 0:
                            raise ValueError(
                                f"LLM evidence excerpt is not present in document {paper.document.document_id}"
                            )
                        passage_end = passage_start + len(excerpt)
                    document_id = paper.document.document_id
                evidence.append(
                    Evidence(
                        work_id=paper.work_id,
                        title=paper.title,
                        url=paper.url,
                        excerpt=excerpt,
                        document_id=document_id,
                        passage_start=passage_start,
                        passage_end=passage_end,
                        context_id=context_workspace.id if context_workspace else None,
                        stance=extracted_evidence.stance,
                    )
                )
            candidates.append(KnowledgeCandidate(claim=claim, evidence=evidence))
        return candidates


def _canonical_bundle_paths(root: Path, entity_path: Path) -> tuple[Path, Path, Path]:
    datasets = root / "datasets"
    if datasets in entity_path.parents:
        bundle = entity_path.parent
        return bundle / "assertions.yaml", bundle / "evidence.yaml", bundle / "revisions.yaml"
    return (
        root / "assertions" / "promoted.yaml",
        root / "evidence" / "promoted.yaml",
        root / "revisions" / "promoted.yaml",
    )


def _find_assertion_record(root: Path, assertion_id: str) -> tuple[Path, list[dict], int] | None:
    candidates: list[Path] = []
    if (root / "assertions").exists():
        candidates.extend(sorted((root / "assertions").glob("*.yaml")))
    if (root / "datasets").exists():
        candidates.extend(sorted((root / "datasets").glob("*/assertions.yaml")))
    for path in candidates:
        records = _read_yaml_list(path)
        for index, record in enumerate(records):
            if record.get("id") == assertion_id:
                return path, records, index
    return None


def _upsert_canonical_records(
    root: Path,
    *,
    entity_path: Path,
    assertion: Assertion,
    evidence_refs: list[EvidenceReference],
    revision: AssertionRevision,
) -> None:
    assertions_path, evidence_path, revisions_path = _canonical_bundle_paths(root, entity_path)

    if evidence_refs:
        existing_evidence = _read_yaml_list(evidence_path)
        evidence_ids = {str(item.get("id")) for item in existing_evidence}
        for ref in evidence_refs:
            if ref.id not in evidence_ids:
                existing_evidence.append(ref.model_dump(mode="json"))
                evidence_ids.add(ref.id)
        _write_yaml_list(evidence_path, existing_evidence)

    found = _find_assertion_record(root, assertion.id)
    if found is not None:
        existing_path, existing_assertions, idx = found
        merged_ids = list(
            dict.fromkeys(
                [*existing_assertions[idx].get("evidence_ids", []), *assertion.evidence_ids]
            )
        )
        if merged_ids != existing_assertions[idx].get("evidence_ids", []):
            existing_assertions[idx]["evidence_ids"] = merged_ids
            _write_yaml_list(existing_path, existing_assertions)
    else:
        existing_assertions = _read_yaml_list(assertions_path)
        existing_assertions.append(assertion.model_dump(mode="json"))
        _write_yaml_list(assertions_path, existing_assertions)

    existing_revisions = _read_yaml_list(revisions_path)
    revision_ids = {str(item.get("id")) for item in existing_revisions}
    if revision.id not in revision_ids:
        existing_revisions.append(revision.model_dump(mode="json"))
        _write_yaml_list(revisions_path, existing_revisions)


def _upsert_yaml_by_id(path: Path, record: dict[str, object]) -> None:
    items = _read_yaml_list(path)
    record_id = record.get("id")
    for idx, existing in enumerate(items):
        if existing.get("id") == record_id:
            items[idx] = record
            _write_yaml_list(path, items)
            return
    items.append(record)
    _write_yaml_list(path, items)


def _infer_entity_domain(
    source_root: Path,
    proposal: EntityProposal,
    batch: DecisionBatch,
    candidates: list[KnowledgeCandidate],
) -> str:
    for candidate in candidates:
        if candidate.claim.subject == proposal.id and candidate.claim.domain.strip():
            return candidate.claim.domain.strip()
    if batch.ontology_proposals:
        return batch.ontology_proposals[0].domain
    if candidates and candidates[0].claim.domain.strip():
        return candidates[0].claim.domain.strip()
    if (source_root / "datasets").exists():
        for domain_dir in sorted(p for p in (source_root / "datasets").iterdir() if p.is_dir()):
            concepts_path = domain_dir / "concepts.yaml"
            if concepts_path.exists():
                ids = {str(item.get("id")) for item in _read_yaml_list(concepts_path)}
                if any(cid in ids for cid in proposal.concept_ids):
                    return domain_dir.name
        if (source_root / "datasets" / "biology").exists():
            return "biology"
    return "core"


def _apply_batch_files(
    source_root: Path,
    batch: DecisionBatch,
    candidates: list[KnowledgeCandidate],
    review: ReviewDecision,
    evaluated_at: datetime,
) -> None:
    for proposal in batch.ontology_proposals:
        if proposal.kind == "concept":
            model = Concept.model_validate({"id": proposal.id, **proposal.payload})
            path = (
                source_root / "ontology" / "concepts.yaml"
                if proposal.domain == "core"
                else source_root / "datasets" / proposal.domain / "concepts.yaml"
            )
            _upsert_yaml_by_id(path, model.model_dump(mode="json", exclude_defaults=True))
        elif proposal.kind == "property":
            model = Property.model_validate({"id": proposal.id, **proposal.payload})
            path = (
                source_root / "ontology" / "properties.yaml"
                if proposal.domain == "core"
                else source_root / "datasets" / proposal.domain / "properties.yaml"
            )
            _upsert_yaml_by_id(path, model.model_dump(mode="json", exclude_defaults=True))
        elif proposal.kind == "rule":
            model = DefeasibleRule.model_validate({"id": proposal.id, **proposal.payload})
            path = (
                source_root / "rules" / "defeasible.yaml"
                if proposal.domain == "core"
                else source_root / "datasets" / proposal.domain / "rules.yaml"
            )
            _upsert_yaml_by_id(path, model.model_dump(mode="json", exclude_defaults=True))

    for proposal in batch.entity_proposals:
        domain = _infer_entity_domain(source_root, proposal, batch, candidates)
        path = (
            source_root / "facts" / "entities.yaml"
            if domain == "core"
            else source_root / "datasets" / domain / "entities.yaml"
        )
        labels = list(dict.fromkeys([proposal.label, *proposal.aliases]))
        entity = Entity(
            id=proposal.id,
            labels=labels,
            instanceOf=proposal.concept_ids[0],
            types=proposal.concept_ids[1:],
            external_ids=proposal.external_ids,
            description=proposal.description,
        )
        _upsert_yaml_by_id(path, entity.model_dump(mode="json", exclude_defaults=True))

    promoter = YamlFactPromoter(source_root)
    for candidate in candidates:
        if candidate.claim.kind != "fact":
            continue
        has_verified = any(
            evidence.stance == "support"
            and evidence.verified_metadata is not None
            and evidence.score_at(evaluated_at) is not None
            for evidence in candidate.evidence
        )
        if has_verified and isinstance(candidate.claim.assertion.object, BooleanValue):
            promoter._promote_files(candidate, evaluated_at)
            continue

        entity_path, _entities, _entity = promoter._find_entity(candidate)
        source_path = promoter._source_path(entity_path)
        source_id = f"source_{review.id}"
        review_source = Source(
            id=source_id,
            type="manual",
            title=f"Manual review ({review.decision}) by {review.reviewer}",
            authors=[review.reviewer],
            publish_date=evaluated_at.date().isoformat(),
            retrieved_date=evaluated_at.date().isoformat(),
            version="1.0.0",
        )
        _upsert_yaml_by_id(source_path, review_source.model_dump(mode="json", exclude_defaults=True))
        passage = next(
            (ev.excerpt for ev in candidate.evidence if ev.excerpt.strip()),
            review.reason,
        )
        ev_ref = EvidenceReference(
            origin="manual",
            source_version_id=source_version_id(source_id, review_source.version),
            work_id=review.id,
            passage=passage,
        )
        assertion = Assertion(
            subject=candidate.claim.assertion.subject,
            predicate=candidate.claim.assertion.predicate,
            object=candidate.claim.assertion.object,
            polarity=candidate.claim.assertion.polarity,
            conditions=candidate.claim.assertion.conditions,
            validity=candidate.claim.assertion.validity,
            evidence_ids=[ev_ref.id],
            premise_ids=candidate.claim.assertion.premise_ids,
            rule_ids=candidate.claim.assertion.rule_ids,
        )
        revision = AssertionRevision(
            assertion_id=assertion.id,
            recorded_at=evaluated_at,
            decision="accepted",
            reason=review.reason,
            evidence_ids=[ev_ref.id],
        )
        _upsert_canonical_records(
            source_root,
            entity_path=entity_path,
            assertion=assertion,
            evidence_refs=[ev_ref],
            revision=revision,
        )


class YamlFactPromoter:
    """Promote approved facts into the common staged publication path."""

    def __init__(
        self,
        project_root: Path,
        *,
        stage_builder: Callable[..., object] | None = None,
        publisher_factory: Callable[..., object] | None = None,
    ) -> None:
        self.project_root = project_root.resolve()
        self._stage_builder = stage_builder
        self._publisher_factory = publisher_factory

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
        if (
            self._stage_builder is not None
            or self._publisher_factory is not None
            or (self.project_root / "ontology").exists()
        ):
            self._publish_staged(candidate, evaluated_at)
        else:
            # Minimal isolated fixtures intentionally lack the full runtime tree.
            self._promote_files(candidate, evaluated_at)

    def _publish_staged(
        self, candidate: KnowledgeCandidate, evaluated_at: datetime
    ) -> None:
        from m3.build import _SOURCE_DIRS, stage_build
        from m3.publisher import Publisher

        stage_builder = self._stage_builder or stage_build
        publisher_factory = self._publisher_factory or Publisher
        with tempfile.TemporaryDirectory(prefix="logos-promotion-") as directory:
            source_root = Path(directory)
            for source_dir in _SOURCE_DIRS:
                source = self.project_root / source_dir
                if source.exists():
                    shutil.copytree(source, source_root / source_dir)
            worker = YamlFactPromoter(source_root)
            worker._promote_files(candidate, evaluated_at)
            artifacts = stage_builder(self.project_root, source_root=source_root)
            publisher_factory(self.project_root).publish(
                artifacts,
                candidate_statuses={candidate.id: "promoted"},
                status_updater=lambda _candidate_id, _status: None,
            )

    def _promote_files(
        self, candidate: KnowledgeCandidate, evaluated_at: datetime
    ) -> None:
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
        evidence_refs: list[EvidenceReference] = []
        for evidence_item, metadata, score in supported:
            assert metadata is not None and score is not None
            source_identity = f"{metadata.canonical_work_id}\x1f{metadata.version_id}"
            source_id = f"source_{hashlib.sha256(source_identity.encode()).hexdigest()[:16]}"
            source_version = metadata.version_id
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
                    version=source_version,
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
                and assertion.get("source_version") == source_version
                for assertion in assertions
            ):
                assertions.append(
                    {
                        "property": candidate.claim.predicate,
                        "source_ref": source_id,
                        "source_version": source_version,
                        "sts_cache": score,
                    }
                )
            passage = evidence_item.excerpt if evidence_item.excerpt.strip() else metadata.title
            start_offset = evidence_item.passage_start
            end_offset = evidence_item.passage_end
            if (
                start_offset is None
                or end_offset is None
                or len(passage) != end_offset - start_offset
            ):
                start_offset = None
                end_offset = None
            evidence_refs.append(
                EvidenceReference(
                    origin="publication",
                    source_version_id=source_version_id(source_id, source_version),
                    work_id=metadata.canonical_work_id,
                    passage=passage,
                    start_offset=start_offset,
                    end_offset=end_offset,
                )
            )

        _write_yaml_list(source_path, sources)
        _write_yaml_list(entity_path, entities)

        unique_evidence_ids = list(dict.fromkeys(ref.id for ref in evidence_refs))
        canonical = Assertion(
            subject=candidate.claim.assertion.subject,
            predicate=candidate.claim.assertion.predicate,
            object=candidate.claim.assertion.object,
            polarity=candidate.claim.assertion.polarity,
            conditions=candidate.claim.assertion.conditions,
            validity=candidate.claim.assertion.validity,
            evidence_ids=unique_evidence_ids,
            premise_ids=candidate.claim.assertion.premise_ids,
            rule_ids=candidate.claim.assertion.rule_ids,
        )
        revision = AssertionRevision(
            assertion_id=canonical.id,
            recorded_at=evaluated_at,
            decision="accepted",
            reason="Promoted verified claim with independent publication evidence.",
            evidence_ids=unique_evidence_ids,
        )
        _upsert_canonical_records(
            self.project_root,
            entity_path=entity_path,
            assertion=canonical,
            evidence_refs=evidence_refs,
            revision=revision,
        )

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
    max_claims: int = Field(default=100, ge=0)
    max_llm_calls: int = Field(default=20, ge=0)
    max_document_bytes: int = Field(default=2_000_000, ge=1)
    max_context_nodes: int = Field(default=32, ge=0)
    max_context_chars: int = Field(default=20_000, ge=1)
    dry_run: bool = False
    minimum_sources: int = Field(default=2, ge=2)
    source_sts_threshold: float = Field(default=0.75, ge=0.0, le=1.0)
    confidence_threshold: float = Field(default=0.85, ge=0.0, le=1.0)
    conflict_margin: float = Field(default=0.10, ge=0.0, le=1.0)


class GrowthReport(BaseModel):
    """Structured, machine-readable outcome of one autonomous run."""

    evaluated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    queries: int = 0
    found_papers: int = 0
    papers: int = 0
    documents: int = 0
    skipped_documents: int = 0
    fetch_errors: int = 0
    search_errors: int = 0
    extraction_errors: int = 0
    llm_calls: int = 0
    context_nodes: int = 0
    candidates: int = 0
    promotions: int = 0
    planned_promotions: int = 0
    source_version: str | None = None
    published_version: str | None = None
    model_version: str | None = None
    reward_previews: list[dict[str, object]] = Field(default_factory=list)
    reward_event_ids: list[str] = Field(default_factory=list)
    reward_settlements: list[dict[str, object]] = Field(default_factory=list)
    skipped_topics: list[str] = Field(default_factory=list)
    source_events: list[dict[str, object]] = Field(default_factory=list)
    evidence_mappings: list[dict[str, object]] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class ScholarSearch(Protocol):
    def search(self, query: str, limit: int) -> list[ScholarPaper]: ...


class ClaimExtractor(Protocol):
    def extract(
        self,
        topic: GrowthTopic,
        papers: list[ScholarPaper],
        *,
        kg_context: list[dict[str, object]] | None = None,
        context_workspace: ContextWorkspace | None = None,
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
        document_loader: Callable[[ScholarPaper], PublicationDocument | None] | None = None,
        context_provider: Callable[[GrowthTopic], list[dict[str, object]]] | None = None,
        version_provider: Callable[[], str | None] | None = None,
        reward_ledger: RewardLedger | None = None,
        reward_policy: RewardPolicy | None = None,
        contributor_id: str = "system",
    ) -> None:
        self.search = search
        self.extractor = extractor
        self.repository = repository
        self.promoter = promoter
        self.policy = policy
        self.active_knowledge = active_knowledge
        self.document_loader = document_loader
        self.context_provider = context_provider
        self.version_provider = version_provider
        self.reward_ledger = reward_ledger
        self.reward_policy = reward_policy or RewardPolicy()
        self.contributor_id = contributor_id

    def _extract(
        self,
        topic: GrowthTopic,
        papers: list[ScholarPaper],
        kg_context: list[dict[str, object]],
        context_workspace: ContextWorkspace | None,
    ) -> list[KnowledgeCandidate]:
        options: dict[str, object] = {"kg_context": kg_context}
        if context_workspace is not None:
            options["context_workspace"] = context_workspace
        try:
            return self.extractor.extract(topic, papers, **options)
        except TypeError as exc:
            if context_workspace is not None:
                raise
            if "kg_context" not in str(exc) and "keyword" not in str(exc):
                raise
            return self.extractor.extract(topic, papers)

    def run(
        self,
        topics: list[GrowthTopic],
        config: GrowthConfig,
        *,
        context_workspace: ContextWorkspace | None = None,
    ) -> GrowthReport:
        model_version = getattr(self.extractor, "model", None)
        report = GrowthReport(
            model_version=model_version if isinstance(model_version, str) else None
        )
        if self.version_provider is not None:
            report.source_version = self.version_provider()
        for topic in topics:
            if config.mode == "bounded" and topic.domain not in config.allowed_domains:
                report.skipped_topics.append(topic.query)
                continue
            if report.queries >= config.max_queries or report.papers >= config.max_papers:
                break

            paper_budget = config.max_papers - report.papers
            try:
                papers = self.search.search(topic.query, paper_budget)[:paper_budget]
            except Exception as exc:
                report.search_errors += 1
                report.errors.append(
                    f"{topic.query}: search failed: {type(exc).__name__}: {exc}"
                )
                report.queries += 1
                continue
            papers = prioritize_open_access_papers(papers)
            report.found_papers += len(papers)
            if self.document_loader is not None:
                enriched: list[ScholarPaper] = []
                for paper in papers:
                    try:
                        document = self.document_loader(paper)
                    except Exception as exc:
                        report.skipped_documents += 1
                        report.fetch_errors += 1
                        report.source_events.append(
                            {
                                "work_id": paper.work_id,
                                "url": paper.url,
                                "status": "failed",
                                "reason": str(exc),
                            }
                        )
                        report.errors.append(
                            f"{topic.query}: document fetch failed for {paper.work_id}: {exc}"
                        )
                        continue
                    if document is not None and len(document.text.encode("utf-8")) > config.max_document_bytes:
                        report.skipped_documents += 1
                        report.fetch_errors += 1
                        report.source_events.append(
                            {
                                "work_id": paper.work_id,
                                "url": paper.url,
                                "status": "failed",
                                "reason": "document exceeds max_document_bytes",
                            }
                        )
                        report.errors.append(
                            f"{topic.query}: document {document.document_id} exceeds max_document_bytes"
                        )
                        continue
                    if document is not None:
                        report.documents += 1
                        report.source_events.append(
                            {
                                "work_id": paper.work_id,
                                "document_id": document.document_id,
                                "provider": document.provider,
                                "access_mode": document.access_mode,
                                "content_sha256": document.content_sha256,
                                "status": "loaded",
                            }
                        )
                    enriched.append(paper.model_copy(update={"document": document}))
                papers = enriched
            report.queries += 1
            report.papers += len(papers)
            if not papers and self.document_loader is not None:
                continue
            kg_context = self.context_provider(topic) if self.context_provider is not None else []
            kg_context = kg_context[: config.max_context_nodes]
            context_chars = 0
            bounded_context: list[dict[str, object]] = []
            for item in kg_context:
                item_chars = len(json.dumps(item, ensure_ascii=False))
                if context_chars + item_chars > config.max_context_chars:
                    break
                bounded_context.append(item)
                context_chars += item_chars
            kg_context = bounded_context
            report.context_nodes += len(kg_context)
            if report.llm_calls >= config.max_llm_calls:
                report.errors.append("LLM call budget exhausted")
                break
            report.llm_calls += 1
            try:
                extracted_candidates = self._extract(
                    topic, papers, kg_context, context_workspace
                )
            except Exception as exc:
                report.extraction_errors += 1
                report.errors.append(
                    f"{topic.query}: extraction failed: {type(exc).__name__}: {exc}"
                )
                continue

            documents_by_id = {
                paper.document.document_id: paper.document
                for paper in papers
                if paper.document is not None
            }
            for candidate in extracted_candidates:
                if report.candidates >= config.max_claims:
                    report.errors.append("claim budget exhausted")
                    break
                report.candidates += 1
                for evidence in candidate.evidence:
                    report.evidence_mappings.append(
                        {
                            "candidate_id": candidate.id,
                            "evidence_id": evidence.id,
                            "document_id": evidence.document_id,
                            "content_sha256": (
                                documents_by_id[evidence.document_id].content_sha256
                                if evidence.document_id in documents_by_id
                                else None
                            ),
                            "passage_start": evidence.passage_start,
                            "passage_end": evidence.passage_end,
                            "stance": evidence.stance,
                            "excerpt": evidence.excerpt,
                        }
                    )
                candidate = (
                    self.repository.merge(candidate)
                    if config.dry_run
                    else self.repository.save(candidate)
                )
                if candidate.status == "promoted":
                    continue
                policy_options = {
                    "related_candidates": self.repository.related_candidates(candidate),
                    "active_knowledge": self.active_knowledge(),
                    "evaluated_at": report.evaluated_at,
                }
                if context_workspace is not None:
                    policy_options["context_workspace"] = context_workspace
                decision = self.policy.evaluate(candidate, **policy_options)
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

                if self.reward_ledger is not None and candidate.evidence:
                    try:
                        event = ContributionEvent(
                            contributor_id=self.contributor_id,
                            candidate_id=candidate.id,
                            evidence_ids=[item.id for item in candidate.evidence],
                            independence_keys=sorted(
                                {
                                    item.verified_metadata.canonical_work_id
                                    for item in candidate.evidence
                                    if item.verified_metadata is not None
                                }
                            ),
                            assertion_ids=[candidate.claim.assertion.id],
                            source_version=report.source_version,
                            synthetic=any(
                                item.verified_metadata is None
                                or item.verified_metadata.verification_ref.startswith("fixture:")
                                for item in candidate.evidence
                            ),
                        )
                        scores = [
                            score
                            for item in candidate.evidence
                            if (score := item.score_at(report.evaluated_at)) is not None
                        ]
                        settlement = self.reward_policy.evaluate(
                            event,
                            promoted=candidate.status == "promoted",
                            novel=decision.action == "promote",
                            source_quality=max(scores, default=0.0),
                            independent=len(event.independence_keys) >= 2,
                            conflict_resolved=decision.action == "conflict",
                        )
                        if config.dry_run:
                            report.reward_previews.append(
                                settlement.model_dump(mode="json")
                            )
                        else:
                            if context_workspace is None:
                                self.reward_ledger.submit(event)
                            else:
                                self.reward_ledger.submit(
                                    event, context_workspace=context_workspace
                                )
                            self.reward_ledger.settle(settlement)
                            report.reward_event_ids.append(event.id)
                            report.reward_settlements.append(
                                settlement.model_dump(mode="json")
                            )
                    except Exception as exc:
                        report.errors.append(
                            f"{topic.query}: reward evaluation failed: {type(exc).__name__}: {exc}"
                        )

        if self.version_provider is not None:
            report.published_version = self.version_provider()
        return report

def _build_document_loader(
    *, enable_fetch: bool
) -> Callable[[ScholarPaper], PublicationDocument | None] | None:
    if not enable_fetch and os.getenv("LOGOS_ENABLE_DOCUMENT_FETCH") != "1":
        return None
    from .publications import PublicationFetchConfig, extract_pmc_id, fetch_publication

    publication_config = PublicationFetchConfig()
    extra_hosts = {
        host.strip().casefold()
        for host in os.getenv("LOGOS_PUBLICATION_HOSTS", "").split(",")
        if host.strip()
    }
    if extra_hosts:
        publication_config = publication_config.model_copy(
            update={"allowed_hosts": publication_config.allowed_hosts | extra_hosts}
        )

    def load_document(paper: ScholarPaper) -> PublicationDocument | None:
        result = fetch_publication(
            paper.url,
            canonical_work_id=paper.work_id,
            config=publication_config,
        )
        if result.document is not None:
            return result.document
        pmc_id = extract_pmc_id(paper.url)
        if pmc_id is not None:
            pmc_result = fetch_publication(
                f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmc_id}/fullTextXML",
                canonical_work_id=paper.work_id,
                text_type="jats_xml",
                config=publication_config,
            )
            if pmc_result.document is not None:
                return pmc_result.document
            raise ValueError(pmc_result.reason or result.reason or "publication document unavailable")
        raise ValueError(result.reason or "publication document unavailable")

    return load_document


def _build_growth_service(
    project_root: Path,
    *,
    serper_api_key: str,
    openai_api_key: str,
    model: str | None = None,
    policy: PromotionPolicy | None = None,
    fetch_documents: bool = False,
    reward_ledger: RewardLedger | None = None,
) -> GrowthService:
    from m1.grounder import Grounder
    from m3.runtime import published_version

    from .publications import build_kg_context

    root = project_root.resolve()
    grounder = Grounder(root)

    return GrowthService(
        search=SerperScholarSearch(api_key=serper_api_key),
        extractor=OpenAIClaimExtractor(
            api_key=openai_api_key,
            model=model or os.getenv("LOGOS_OPENAI_MODEL", "gpt-4o-mini"),
            grounder=grounder,
        ),
        repository=CandidateRepository(root / "candidates"),
        promoter=YamlFactPromoter(root),
        policy=policy or PromotionPolicy(),
        active_knowledge=lambda: load_kg(root),
        document_loader=_build_document_loader(enable_fetch=fetch_documents),
        context_provider=lambda topic: build_kg_context(root, topic.query.split()).nodes,
        version_provider=lambda: published_version(root),
        reward_ledger=reward_ledger,
    )


def create_growth_service(project_root: Path) -> GrowthService:
    """Create the one controlled growth path used by explicit legacy entrypoints."""
    return _build_growth_service(
        project_root,
        serper_api_key=os.environ["SERPER_API_KEY"],
        openai_api_key=os.environ["OPENAI_API_KEY"],
    )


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
    parser.add_argument("--project-root", type=Path, default=None, help="Logos repository root")
    parser.add_argument("--config", type=Path, default=None, help="Growth YAML configuration")
    parser.add_argument("--mode", choices=("bounded", "open"), default=None)
    parser.add_argument("--allowed-domain", action="append", default=None)
    parser.add_argument("--max-queries", type=int, default=None)
    parser.add_argument("--max-papers", type=int, default=None)
    parser.add_argument("--max-promotions", type=int, default=None)
    parser.add_argument("--max-claims", type=int, default=None)
    parser.add_argument("--max-llm-calls", type=int, default=None)
    parser.add_argument("--max-document-bytes", type=int, default=None)
    parser.add_argument("--max-context-nodes", type=int, default=None)
    parser.add_argument("--max-context-chars", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true", default=None)
    parser.add_argument(
        "--fetch-documents",
        action="store_true",
        default=False,
        help="Allow-listed Open-Access-Volltexte statt bloßer Snippets laden",
    )
    parser.add_argument(
        "--reward-preview",
        action="store_true",
        help="Reward-Faktoren mutationsfrei berechnen",
    )
    return parser


def _review_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="orchestrator.knowledge_growth review",
        description="Inspect and explicitly approve staged entity, ontology, and candidate batches.",
    )
    subparsers = parser.add_subparsers(dest="review_command", required=True)

    list_parser = subparsers.add_parser("list", help="List staged candidates and decision batches")
    list_parser.add_argument("--project-root", type=Path, default=None)
    list_parser.add_argument("--status", default="needs_review")

    approve_parser = subparsers.add_parser(
        "approve", help="Validate and atomically publish an explicitly approved DecisionBatch"
    )
    approve_parser.add_argument("--project-root", type=Path, default=None)
    approve_parser.add_argument("--batch", required=True, help="Batch ID or path to batch YAML")
    approve_parser.add_argument(
        "--decision",
        required=True,
        choices=("conflict", "replacement", "retraction", "ontology_change"),
    )
    approve_parser.add_argument("--reviewer", required=True)
    approve_parser.add_argument("--reason", required=True)
    approve_parser.add_argument("--approve", action="store_true", default=False)
    approve_parser.add_argument("--candidate-id", action="append", default=[])
    approve_parser.add_argument("--ontology-id", action="append", default=[])
    approve_parser.add_argument("--assertion-id", action="append", default=[])
    return parser


def _review_main(argv: list[str]) -> int:
    parser = _review_parser()
    args = parser.parse_args(argv)
    default_root = Path(__file__).resolve().parent.parent
    project_root = (args.project_root or default_root).resolve()
    repository = CandidateRepository(project_root / "candidates")
    service = DecisionBatchService(
        repository=repository,
        active_knowledge=lambda: load_kg(project_root),
        project_root=project_root,
    )

    if args.review_command == "list":
        status = None if args.status == "all" else args.status
        candidates = service.list_pending_candidates(status=status)
        batches = service.list_batches()
        payload = {
            "candidates": [item.model_dump(mode="json") for item in candidates],
            "decision_batches": [item.model_dump(mode="json") for item in batches],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    batch_arg = Path(args.batch)
    try:
        if batch_arg.is_file():
            batch = DecisionBatch.model_validate(
                yaml.safe_load(batch_arg.read_text(encoding="utf-8"))
            )
        else:
            batch = repository.get_decision_batch(args.batch)
        review = ReviewDecision(
            batch_id=batch.id,
            decision=args.decision,
            approved=args.approve,
            reviewer=args.reviewer,
            reason=args.reason,
            candidate_ids=list(args.candidate_id),
            ontology_ids=list(args.ontology_id),
            assertion_ids=list(args.assertion_id),
        )
        result = service.approve_and_publish(batch, review, project_root=project_root)
    except Exception as exc:
        print(f"Review aborted: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    effective_argv = sys.argv[1:] if argv is None else list(argv)
    if effective_argv and effective_argv[0] == "review":
        return _review_main(effective_argv[1:])

    parser = _argument_parser()
    args = parser.parse_args(effective_argv)
    project_root = (args.project_root or Path(__file__).resolve().parent.parent).resolve()
    config_path = args.config or project_root / "growth.yaml"
    base = load_growth_config(config_path).model_dump(mode="python")
    overrides = {
        "mode": args.mode,
        "allowed_domains": set(args.allowed_domain) if args.allowed_domain is not None else None,
        "max_queries": args.max_queries,
        "max_papers": args.max_papers,
        "max_promotions": args.max_promotions,
        "max_claims": args.max_claims,
        "max_llm_calls": args.max_llm_calls,
        "max_document_bytes": args.max_document_bytes,
        "max_context_nodes": args.max_context_nodes,
        "max_context_chars": args.max_context_chars,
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

    service = _build_growth_service(
        project_root,
        serper_api_key=serper_key,
        openai_api_key=openai_key,
        policy=PromotionPolicy(
            minimum_sources=config.minimum_sources,
            source_sts_threshold=config.source_sts_threshold,
            confidence_threshold=config.confidence_threshold,
            conflict_margin=config.conflict_margin,
        ),
        fetch_documents=args.fetch_documents,
        reward_ledger=(
            RewardLedger(project_root / "incentives") if args.reward_preview else None
        ),
    )
    topics = [GrowthTopic(query=query, domain=args.domain) for query in args.topic]
    report = service.run(topics, config)
    print(report.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

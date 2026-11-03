"""Pydantic models for the KG (Concept, Property, Entity, DefeasibleRule).

See DOCS.md section 2.2.2 for identifier conventions and field semantics.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    field_validator,
    model_validator,
)

_ASP_IDENT = re.compile(r"^[a-z][a-z0-9_]*$")


def _check_ident(value: str, field_name: str) -> str:
    if not _ASP_IDENT.match(value):
        raise ValueError(
            f"{field_name}={value!r} must match {_ASP_IDENT.pattern} "
            "(lowercase letters, digits, underscores; start with letter)"
        )
    return value


def normalize_alias(value: str) -> str:
    """Normalize Unicode, casing and whitespace without merging distinct tokens."""
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _validate_external_ids(values: dict[str, str], prefix: str, field_name: str) -> dict[str, str]:
    for provider, external_id in values.items():
        _check_ident(provider, f"{field_name} provider")
        if not external_id.strip():
            raise ValueError(f"{field_name} values must not be empty")
        if provider == "wikidata" and not re.fullmatch(rf"{prefix}[1-9][0-9]*", external_id):
            raise ValueError(f"{field_name}.wikidata must be a {prefix}-ID")
    return values


class Concept(BaseModel):
    """A class in the taxonomy. subClassOf becomes ASP lift rules."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    aliases: list[str] = Field(default_factory=list)
    subClassOf: list[str] = Field(default_factory=list)
    description: str | None = None
    external_ids: dict[str, str] = Field(default_factory=dict)
    version: str | None = None
    created_at: str | None = None

    @field_validator("id")
    @classmethod
    def _id_is_asp_safe(cls, v: str) -> str:
        return _check_ident(v, "Concept.id")

    @field_validator("aliases")
    @classmethod
    def _aliases_are_nonempty_and_unique(cls, values: list[str]) -> list[str]:
        if any(not value.strip() for value in values):
            raise ValueError("Concept.aliases must not contain empty values")
        if len(values) != len(set(values)):
            raise ValueError("Concept.aliases must be unique")
        return values

    @field_validator("subClassOf")
    @classmethod
    def _parents_are_asp_safe(cls, v: list[str]) -> list[str]:
        for parent in v:
            _check_ident(parent, "Concept.subClassOf[*]")
        return v

    @field_validator("external_ids")
    @classmethod
    def _wikidata_item_ids_are_valid(cls, v: dict[str, str]) -> dict[str, str]:
        return _validate_external_ids(v, "Q", "Concept.external_ids")


class Property(BaseModel):
    """A relation with a typed signature and explicit object cardinality."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    description: str | None = None
    subject_types: list[str] = Field(default_factory=list)
    object_type: Literal["boolean", "entity", "measurement"] = "boolean"
    object_types: list[str] = Field(default_factory=list)
    unit_ids: list[str] = Field(default_factory=list)
    cardinality: Literal["one", "many"] = "one"
    external_ids: dict[str, str] = Field(default_factory=dict)
    version: str | None = None
    created_at: str | None = None

    @field_validator("id")
    @classmethod
    def _id_is_asp_safe(cls, v: str) -> str:
        return _check_ident(v, "Property.id")

    @field_validator("subject_types", "object_types", "unit_ids")
    @classmethod
    def _signature_ids_are_asp_safe(cls, values: list[str]) -> list[str]:
        for value in values:
            _check_ident(value, "Property signature[*]")
        if len(values) != len(set(values)):
            raise ValueError("Property signature values must be unique")
        return values

    @field_validator("external_ids")
    @classmethod
    def _wikidata_property_ids_are_valid(cls, v: dict[str, str]) -> dict[str, str]:
        return _validate_external_ids(v, "P", "Property.external_ids")

    @model_validator(mode="after")
    def _signature_matches_value_type(self) -> Property:
        if self.object_type == "entity" and not self.object_types:
            raise ValueError("entity relations require at least one object type")
        if self.object_type == "measurement" and not self.unit_ids:
            raise ValueError("measurement relations require at least one unit id")
        if self.object_type != "entity" and self.object_types:
            raise ValueError("object_types are only valid for entity relations")
        if self.object_type != "measurement" and self.unit_ids:
            raise ValueError("unit_ids are only valid for measurement relations")
        return self


class BooleanValue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["boolean"] = "boolean"
    value: StrictBool


class EntityValue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["entity"] = "entity"
    entity_id: str

    @field_validator("entity_id")
    @classmethod
    def _entity_id_is_asp_safe(cls, v: str) -> str:
        return _check_ident(v, "EntityValue.entity_id")


class MeasurementValue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["measurement"] = "measurement"
    value: StrictInt | StrictFloat
    unit_id: str

    @field_validator("unit_id")
    @classmethod
    def _unit_id_is_asp_safe(cls, v: str) -> str:
        return _check_ident(v, "MeasurementValue.unit_id")


AssertionValue = Annotated[
    BooleanValue | EntityValue | MeasurementValue, Field(discriminator="kind")
]


class AssertionCondition(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    key: str
    value: AssertionValue

    @field_validator("key")
    @classmethod
    def _key_is_asp_safe(cls, v: str) -> str:
        return _check_ident(v, "AssertionCondition.key")


class EvidenceReference(BaseModel):
    """An exact passage or external statement pinned to an immutable source version."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = ""
    origin: Literal["publication", "wikidata", "manual"]
    source_version_id: str
    work_id: str | None = None
    passage: str | None = None
    start_offset: int | None = Field(default=None, ge=0)
    end_offset: int | None = Field(default=None, ge=0)
    external_statement_id: str | None = None

    @field_validator("source_version_id")
    @classmethod
    def _source_version_id_is_safe(cls, value: str) -> str:
        return _check_ident(value, "EvidenceReference.source_version_id")

    @field_validator("work_id")
    @classmethod
    def _work_id_is_normalized(cls, value: str | None) -> str | None:
        normalized = normalize_alias(value) if value is not None else None
        if normalized == "":
            raise ValueError("work_id must not be empty")
        return normalized

    @model_validator(mode="after")
    def _evidence_is_locatable(self) -> EvidenceReference:
        if self.origin == "publication" and (not self.work_id or not self.passage):
            raise ValueError("publication evidence requires a work id and exact passage")
        if self.origin == "wikidata" and not self.external_statement_id:
            raise ValueError("Wikidata evidence requires an external statement id")
        if self.origin == "manual" and not (self.work_id or self.passage):
            raise ValueError("manual evidence requires a work id or passage")
        if (self.start_offset is None) != (self.end_offset is None):
            raise ValueError("evidence passage offsets must be supplied together")
        if self.start_offset is not None:
            if self.end_offset <= self.start_offset:
                raise ValueError("evidence end_offset must follow start_offset")
            if self.passage is not None and len(self.passage) != self.end_offset - self.start_offset:
                raise ValueError("evidence offsets must match the exact passage length")
        return self

    @property
    def independence_key(self) -> str:
        return self.work_id or f"source:{self.source_version_id}"

    @model_validator(mode="after")
    def _assign_stable_id(self) -> EvidenceReference:
        expected = evidence_reference_id(self)
        if self.id and self.id != expected:
            raise ValueError("EvidenceReference.id does not match its source passage")
        object.__setattr__(self, "id", expected)
        return self


def evidence_reference_id(evidence: EvidenceReference) -> str:
    identity = {
        "origin": evidence.origin,
        "source_version_id": evidence.source_version_id,
        "work_id": evidence.work_id,
        "passage": evidence.passage,
        "start_offset": evidence.start_offset,
        "end_offset": evidence.end_offset,
        "external_statement_id": evidence.external_statement_id,
    }
    digest = hashlib.sha256(
        json.dumps(identity, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()[:24]
    return f"evidence_{digest}"


class DatePoint(BaseModel):
    """A calendar date retaining whether the source gave year, month or day precision."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    value: str
    precision: Literal["year", "month", "day"]

    @model_validator(mode="after")
    def _date_matches_precision(self) -> DatePoint:
        try:
            if self.precision == "year" and re.fullmatch(r"[0-9]{4}", self.value):
                year = int(self.value)
                if 1 <= year <= 9999:
                    return self
            elif self.precision == "month" and re.fullmatch(r"[0-9]{4}-[0-9]{2}", self.value):
                date.fromisoformat(self.value + "-01")
                return self
            elif self.precision == "day":
                date.fromisoformat(self.value)
                return self
        except ValueError:
            pass
        raise ValueError("date value must be valid ISO text at the declared precision")

    def bounds(self) -> tuple[int, int]:
        """Return the half-open calendar bucket at this precision as ordinals."""
        if self.precision == "year":
            year = int(self.value)
            start = date(year, 1, 1).toordinal()
            end = date(year + 1, 1, 1).toordinal() if year < 9999 else date.max.toordinal() + 1
        elif self.precision == "month":
            year, month = map(int, self.value.split("-"))
            start = date(year, month, 1).toordinal()
            if month == 12:
                end = date(year + 1, 1, 1).toordinal() if year < 9999 else date.max.toordinal() + 1
            else:
                end = date(year, month + 1, 1).toordinal()
        else:
            start = date.fromisoformat(self.value).toordinal()
            end = start + 1
        return start, end


class DateBoundary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    state: Literal["date", "open", "unknown"] = "unknown"
    value: DatePoint | None = None

    @model_validator(mode="after")
    def _value_matches_state(self) -> DateBoundary:
        if (self.state == "date") != (self.value is not None):
            raise ValueError("date boundaries require a date value; open/unknown do not")
        return self


class UnspecifiedValidity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["unspecified"] = "unspecified"


class TimelessValidity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["timeless"] = "timeless"


class IntervalValidity(BaseModel):
    """Valid_from is inclusive and valid_to exclusive; partial dates stay uncertain."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["interval"] = "interval"
    valid_from: DateBoundary = Field(default_factory=DateBoundary)
    valid_to: DateBoundary = Field(default_factory=DateBoundary)

    @model_validator(mode="after")
    def _bounds_are_ordered(self) -> IntervalValidity:
        start = self.valid_from.value
        end = self.valid_to.value
        if start is not None and end is not None:
            start_first, start_after = start.bounds()
            end_first, end_after = end.bounds()
            definitely_reversed = start_first >= end_after
            same_day_empty = (
                start.precision == end.precision == "day" and start_first >= end_first
            )
            if definitely_reversed or same_day_empty:
                raise ValueError("valid_from must precede valid_to")
        return self

    def contains(self, valid_at: DatePoint) -> bool | None:
        """Return None when date precision or unknown bounds prevent a safe answer."""
        query_start, query_after = valid_at.bounds()

        def after_start(boundary: DateBoundary) -> bool | None:
            if boundary.state == "open":
                return True
            if boundary.state == "unknown":
                return None
            start, after = boundary.value.bounds()
            if boundary.value.precision == "day":
                if query_start >= start:
                    return True
                return False if query_after <= start else None
            if query_start >= after:
                return True
            return False if query_after <= start else None

        def before_end(boundary: DateBoundary) -> bool | None:
            if boundary.state == "open":
                return True
            if boundary.state == "unknown":
                return None
            start, after = boundary.value.bounds()
            if boundary.value.precision == "day":
                if query_after <= start:
                    return True
                return False if query_start >= start else None
            if query_after <= start:
                return True
            return False if query_start >= after else None

        start_match = after_start(self.valid_from)
        end_match = before_end(self.valid_to)
        if start_match is False or end_match is False:
            return False
        if start_match is None or end_match is None:
            return None
        return True


ValidityReference = Annotated[
    UnspecifiedValidity | IntervalValidity | TimelessValidity,
    Field(discriminator="kind"),
]


class Assertion(BaseModel):
    """A typed, polarized relation instance with its qualifying conditions."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = ""
    subject: str
    predicate: str
    object: AssertionValue
    polarity: Literal["positive", "negative"] = "positive"
    conditions: list[AssertionCondition] = Field(default_factory=list)
    validity: ValidityReference = Field(default_factory=UnspecifiedValidity)
    evidence_ids: list[str] = Field(default_factory=list)
    premise_ids: list[str] = Field(default_factory=list)
    rule_ids: list[str] = Field(default_factory=list)

    @field_validator("subject", "predicate")
    @classmethod
    def _reference_ids_are_asp_safe(cls, v: str) -> str:
        return _check_ident(v, "Assertion reference")

    @field_validator("premise_ids", "rule_ids")
    @classmethod
    def _derivation_references_are_safe(cls, values: list[str]) -> list[str]:
        for value in values:
            _check_ident(value, "Assertion derivation reference")
        if len(values) != len(set(values)):
            raise ValueError("Assertion derivation references must be unique")
        return values

    @field_validator("evidence_ids")
    @classmethod
    def _evidence_ids_are_safe_and_unique(cls, values: list[str]) -> list[str]:
        for value in values:
            _check_ident(value, "Assertion.evidence_ids[*]")
        if len(values) != len(set(values)):
            raise ValueError("Assertion evidence references must be unique")
        return values

    @model_validator(mode="after")
    def _assign_stable_id(self) -> Assertion:
        expected = assertion_id(self)
        if self.id and self.id != expected:
            raise ValueError("Assertion.id does not match its normalized content")
        object.__setattr__(self, "id", expected)
        return self

    def is_valid_at(self, valid_at: DatePoint) -> bool | None:
        if isinstance(self.validity, UnspecifiedValidity):
            return None
        if isinstance(self.validity, TimelessValidity):
            return True
        return self.validity.contains(valid_at)


def _canonical_conditions(assertion: Assertion) -> list[dict]:
    conditions = {
        json.dumps(condition.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
        for condition in assertion.conditions
    }
    return [json.loads(condition) for condition in sorted(conditions)]


def assertion_id(assertion: Assertion) -> str:
    """Return a stable identity independent of condition order or evidence."""
    identity = {
        "subject": assertion.subject,
        "predicate": assertion.predicate,
        "object": assertion.object.model_dump(mode="json"),
        "polarity": assertion.polarity,
        "conditions": _canonical_conditions(assertion),
        "validity": assertion.validity.model_dump(mode="json"),
    }
    digest = hashlib.sha256(
        json.dumps(identity, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()[:24]
    return f"assertion_{digest}"


def assertion_comparison_key(
    assertion: Assertion, cardinality: Literal["one", "many"]
) -> str:
    """Group opposing claims; single-valued relations also compare different objects."""
    comparison = {
        "subject": assertion.subject,
        "predicate": assertion.predicate,
        "conditions": _canonical_conditions(assertion),
    }
    if cardinality == "many":
        comparison["object"] = assertion.object.model_dump(mode="json")
    return json.dumps(comparison, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


class AssertionRevision(BaseModel):
    """A knowledge-time decision for an assertion; valid time stays on the assertion."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = ""
    assertion_id: str
    recorded_at: datetime
    decision: Literal["accepted", "conflicted", "retracted", "superseded"]
    reason: str
    evidence_ids: list[str] = Field(default_factory=list)
    supersedes: list[str] = Field(default_factory=list)
    retracts: list[str] = Field(default_factory=list)

    @field_validator("assertion_id", "supersedes", "retracts")
    @classmethod
    def _assertion_references_are_safe(cls, values):
        if isinstance(values, str):
            return _check_ident(values, "AssertionRevision.assertion_id")
        for value in values:
            _check_ident(value, "AssertionRevision assertion reference")
        if len(values) != len(set(values)):
            raise ValueError("AssertionRevision references must be unique")
        return values

    @field_validator("evidence_ids")
    @classmethod
    def _evidence_references_are_safe(cls, values: list[str]) -> list[str]:
        for value in values:
            _check_ident(value, "AssertionRevision.evidence_ids[*]")
        if len(values) != len(set(values)):
            raise ValueError("AssertionRevision evidence references must be unique")
        return values

    @field_validator("recorded_at")
    @classmethod
    def _recorded_at_is_aware_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("recorded_at must include a timezone")
        return value.astimezone(UTC)

    @field_validator("reason")
    @classmethod
    def _reason_is_nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("revision reason must not be empty")
        return value.strip()

    @model_validator(mode="after")
    def _assign_stable_id(self) -> AssertionRevision:
        expected = revision_id(self)
        if self.id and self.id != expected:
            raise ValueError("AssertionRevision.id does not match its content")
        object.__setattr__(self, "id", expected)
        return self


def revision_id(revision: AssertionRevision) -> str:
    identity = {
        "assertion_id": revision.assertion_id,
        "recorded_at": revision.recorded_at.isoformat(),
        "decision": revision.decision,
        "reason": revision.reason,
        "evidence_ids": sorted(revision.evidence_ids),
        "supersedes": sorted(revision.supersedes),
        "retracts": sorted(revision.retracts),
    }
    digest = hashlib.sha256(
        json.dumps(identity, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()[:24]
    return f"revision_{digest}"


class PropertyAssertion(BaseModel):
    """An entity has/lacks a property, with provenance and confidence.

    hasProperty and lacksProperty are both first-class to avoid relying
    on closed-world assumption -- lacking flight differs from unknown flight.
    """

    model_config = ConfigDict(extra="forbid")

    property: str
    value: bool = True  # for hasProperty: true. lacksProperty uses value=false
    sources: list[str] = Field(default_factory=list)
    confidence: float = 1.0

    @field_validator("property")
    @classmethod
    def _prop_is_asp_safe(cls, v: str) -> str:
        return _check_ident(v, "PropertyAssertion.property")

    @field_validator("confidence")
    @classmethod
    def _confidence_in_unit_interval(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError(f"confidence must be in [0,1], got {v}")
        return v


class SourceMetrics(BaseModel):
    """Metrics associated with a source used to compute STS."""

    model_config = ConfigDict(extra="forbid")

    citations: int = 0
    impact_factor: float = 0.0
    domain_authority: int = 0
    peer_reviewed: bool = False


class Source(BaseModel):
    """A versioned information source with metrics."""

    model_config = ConfigDict(extra="forbid")

    id: str
    type: str  # academic_paper, preprint, manual, blog, social_media
    url: str | None = None
    title: str
    authors: list[str] = Field(default_factory=list)
    venue: str | None = None
    publish_date: str
    retrieved_date: str
    version: str = "1.0.0"
    metrics: SourceMetrics = Field(default_factory=SourceMetrics)

    @field_validator("id")
    @classmethod
    def _id_is_asp_safe(cls, v: str) -> str:
        return _check_ident(v, "Source.id")


class SourceVersion(BaseModel):
    """A source metadata snapshot; later Source updates cannot rewrite this record."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = ""
    source: Source
    content_hash: str | None = None

    @field_validator("source", mode="before")
    @classmethod
    def _copy_source_snapshot(cls, value):
        return value.model_dump(mode="json") if isinstance(value, Source) else value

    @model_validator(mode="after")
    def _assign_stable_id(self) -> SourceVersion:
        expected = source_version_id(self.source.id, self.source.version)
        if self.id and self.id != expected:
            raise ValueError("SourceVersion.id does not match source id and version")
        object.__setattr__(self, "id", expected)
        return self


def source_version_id(source_id: str, version: str) -> str:
    _check_ident(source_id, "SourceVersion.source_id")
    if not version.strip():
        raise ValueError("SourceVersion.version must not be empty")
    digest = hashlib.sha256(f"{source_id}\0{version}".encode()).hexdigest()[:24]
    return f"source_version_{digest}"


class WeightedPropertyAssertion(BaseModel):
    """An assertion about an entity property, backed by a versioned source and cached score."""

    model_config = ConfigDict(extra="forbid")

    property: str
    value: bool = True
    source_ref: str
    source_version: str = "1.0.0"
    sts_cache: float | None = None

    @field_validator("property")
    @classmethod
    def _prop_is_asp_safe(cls, v: str) -> str:
        return _check_ident(v, "WeightedPropertyAssertion.property")

    @field_validator("sts_cache")
    @classmethod
    def _sts_in_unit_interval(cls, v: float | None) -> float | None:
        if v is not None and not 0.0 <= v <= 1.0:
            raise ValueError(f"sts_cache must be in [0,1], got {v}")
        return v


class Entity(BaseModel):
    """A concrete entity. abnormalFor lists rules this entity is an exception to."""

    model_config = ConfigDict(extra="forbid")

    id: str
    labels: list[str] = Field(default_factory=list)
    instanceOf: str
    types: list[str] = Field(default_factory=list)
    hasProperty: list[PropertyAssertion | WeightedPropertyAssertion] = Field(default_factory=list)
    lacksProperty: list[PropertyAssertion | WeightedPropertyAssertion] = Field(default_factory=list)
    abnormalFor: list[str] = Field(default_factory=list)
    description: str | None = None
    external_ids: dict[str, str] = Field(default_factory=dict)
    version: str | None = None
    created_at: str | None = None

    @field_validator("id")
    @classmethod
    def _id_is_asp_safe(cls, v: str) -> str:
        return _check_ident(v, "Entity.id")

    @field_validator("external_ids")
    @classmethod
    def _wikidata_item_ids_are_valid(cls, v: dict[str, str]) -> dict[str, str]:
        return _validate_external_ids(v, "Q", "Entity.external_ids")

    @field_validator("instanceOf")
    @classmethod
    def _class_is_asp_safe(cls, v: str) -> str:
        return _check_ident(v, "Entity.instanceOf")

    @field_validator("types")
    @classmethod
    def _types_are_asp_safe_and_unique(cls, values: list[str]) -> list[str]:
        for value in values:
            _check_ident(value, "Entity.types[*]")
        if len(values) != len(set(values)):
            raise ValueError("Entity.types must not contain duplicate concept ids")
        return values

    @property
    def all_types(self) -> list[str]:
        """Return the normalized primary and additional concept assignments."""
        return list(dict.fromkeys((self.instanceOf, *self.types)))

    @field_validator("abnormalFor")
    @classmethod
    def _abnormals_are_asp_safe(cls, v: list[str]) -> list[str]:
        for r in v:
            _check_ident(r, "Entity.abnormalFor[*]")
        return v


class DefeasibleRule(BaseModel):
    """A default rule. Materializes to: consequent(X) :- antecedent(X), not ab_marker(X)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    strength: Literal["default", "strict"] = "default"
    antecedent_concept: str
    ab_marker: str
    consequent_predicate: str
    description: str | None = None
    sources: list[str] = Field(default_factory=list)
    version: str | None = None
    created_at: str | None = None

    @field_validator("id", "antecedent_concept", "consequent_predicate")
    @classmethod
    def _basic_ident(cls, v: str) -> str:
        return _check_ident(v, "DefeasibleRule field")

    @field_validator("ab_marker")
    @classmethod
    def _ab_marker_prefixed(cls, v: str) -> str:
        # ab_ prefix makes the exception semantics visible in generated ASP.
        _check_ident(v, "DefeasibleRule.ab_marker")
        if not v.startswith("ab_"):
            raise ValueError(f"ab_marker={v!r} must start with 'ab_'")
        return v


class KnowledgeGraph(BaseModel):
    """The whole loaded KG. Use validate_references() to check cross-links."""

    model_config = ConfigDict(extra="forbid")

    concepts: dict[str, Concept] = Field(default_factory=dict)
    properties: dict[str, Property] = Field(default_factory=dict)
    entities: dict[str, Entity] = Field(default_factory=dict)
    rules: dict[str, DefeasibleRule] = Field(default_factory=dict)
    sources: dict[str, Source] = Field(default_factory=dict)
    assertions: list[Assertion] = Field(default_factory=list)
    revisions: list[AssertionRevision] = Field(default_factory=list)
    source_versions: list[SourceVersion] = Field(default_factory=list)
    evidence: list[EvidenceReference] = Field(default_factory=list)

    def assertions_as_known_at(self, known_at: datetime | None = None) -> list[Assertion]:
        """Return assertions known at a revision time; never infer missing history."""
        if known_at is not None:
            if known_at.tzinfo is None or known_at.utcoffset() is None:
                raise ValueError("known_at must include a timezone")
            known_at = known_at.astimezone(UTC)
        events: dict[str, list[AssertionRevision]] = {}
        withdrawn: set[str] = set()
        for revision in self.revisions:
            if known_at is not None and revision.recorded_at > known_at:
                continue
            events.setdefault(revision.assertion_id, []).append(revision)
            withdrawn.update(revision.supersedes)
            withdrawn.update(revision.retracts)

        visible: list[Assertion] = []
        for assertion in self.assertions:
            if assertion.id in withdrawn:
                continue
            history = events.get(assertion.id, [])
            if known_at is not None and not history:
                continue
            if history:
                latest = max(history, key=lambda item: item.recorded_at)
                if latest.decision not in {"accepted", "conflicted"}:
                    continue
            visible.append(assertion)
        return sorted(visible, key=lambda item: item.id)

    def assertions_valid_at(
        self, valid_at: DatePoint, *, known_at: datetime | None = None
    ) -> list[Assertion]:
        """Return only assertions whose validity is positively established."""
        return [
            assertion
            for assertion in self.assertions_as_known_at(known_at)
            if assertion.is_valid_at(valid_at) is True
        ]

    def validate_assertions(self, assertions: list[Assertion] | None = None) -> list[str]:
        """Validate assertion endpoints, relation signatures, units and conditions."""
        errors: list[str] = []
        records = self.assertions if assertions is None else assertions

        def has_type(entity: Entity, expected: list[str]) -> bool:
            pending = entity.all_types.copy()
            seen: set[str] = set()
            while pending:
                current = pending.pop()
                if current in seen or current not in self.concepts:
                    continue
                if current in expected:
                    return True
                seen.add(current)
                pending.extend(self.concepts[current].subClassOf)
            return False

        def check_value(value: AssertionValue, relation: Property, location: str) -> None:
            if value.kind != relation.object_type:
                errors.append(
                    f"{location} relation {relation.id!r} expects {relation.object_type!r}, "
                    f"got {value.kind!r}"
                )
            elif isinstance(value, EntityValue):
                entity = self.entities.get(value.entity_id)
                if entity is None:
                    errors.append(f"{location} has unknown entity object {value.entity_id!r}")
                elif not has_type(entity, relation.object_types):
                    errors.append(
                        f"{location} entity object {value.entity_id!r} does not match "
                        f"object types {relation.object_types!r}"
                    )
            elif isinstance(value, MeasurementValue) and value.unit_id not in relation.unit_ids:
                errors.append(
                    f"{location} uses unsupported unit {value.unit_id!r} "
                    f"for relation {relation.id!r}"
                )

        for index, assertion in enumerate(records):
            location = f"Assertion[{index}]"
            subject = self.entities.get(assertion.subject)
            if subject is None:
                errors.append(f"{location} has unknown subject {assertion.subject!r}")
            relation = self.properties.get(assertion.predicate)
            if relation is None:
                errors.append(f"{location} has unknown relation {assertion.predicate!r}")
                continue
            if subject is not None and relation.subject_types and not has_type(
                subject, relation.subject_types
            ):
                errors.append(
                    f"{location} subject {assertion.subject!r} does not match "
                    f"subject types {relation.subject_types!r}"
                )
            check_value(assertion.object, relation, location)
            for condition in assertion.conditions:
                condition_relation = self.properties.get(condition.key)
                if condition_relation is None:
                    errors.append(
                        f"{location} has unknown condition relation {condition.key!r}"
                    )
                    continue
                if (
                    subject is not None
                    and condition_relation.subject_types
                    and not has_type(subject, condition_relation.subject_types)
                ):
                    errors.append(
                        f"{location} subject does not match condition relation "
                        f"{condition.key!r}"
                    )
                check_value(condition.value, condition_relation, f"{location} condition")
        return errors

    def validate_references(self) -> list[str]:
        """Check cross-references. Returns a list of error messages; empty if OK."""
        errors: list[str] = []

        # Concept.subClassOf must reference real concepts.
        for cid, c in self.concepts.items():
            for parent in c.subClassOf:
                if parent not in self.concepts:
                    errors.append(
                        f"Concept {cid!r}.subClassOf references unknown concept {parent!r}"
                    )

        # External Wikidata identities map to at most one node of each kind.
        for kind, nodes in (
            ("concept", self.concepts),
            ("property", self.properties),
            ("entity", self.entities),
        ):
            seen_external: dict[str, str] = {}
            for node_id, node in nodes.items():
                external_id = node.external_ids.get("wikidata")
                if external_id in seen_external:
                    errors.append(
                        f"Duplicate Wikidata {kind} id {external_id!r}: "
                        f"{seen_external[external_id]!r} and {node_id!r}"
                    )
                elif external_id:
                    seen_external[external_id] = node_id

        # Relation signatures must refer to declared argument concepts.
        for pid, p in self.properties.items():
            for cid in (*p.subject_types, *p.object_types):
                if cid not in self.concepts:
                    errors.append(f"Property {pid!r} signature references unknown concept {cid!r}")

        errors.extend(self.validate_assertions())

        assertion_ids = {assertion.id for assertion in self.assertions}
        if len(assertion_ids) != len(self.assertions):
            errors.append("Duplicate assertion identity in KnowledgeGraph.assertions")
        source_version_ids = [version.id for version in self.source_versions]
        if len(source_version_ids) != len(set(source_version_ids)):
            errors.append("Duplicate source version identity in KnowledgeGraph.source_versions")
        known_source_versions = set(source_version_ids)
        for version in self.source_versions:
            if version.source.id not in self.sources:
                errors.append(
                    f"SourceVersion {version.id!r} references unknown source {version.source.id!r}"
                )

        evidence_ids = [evidence.id for evidence in self.evidence]
        if len(evidence_ids) != len(set(evidence_ids)):
            errors.append("Duplicate evidence identity in KnowledgeGraph.evidence")
        known_evidence_ids = set(evidence_ids)
        for evidence in self.evidence:
            if evidence.source_version_id not in known_source_versions:
                errors.append(
                    f"Evidence {evidence.id!r} references unknown source version "
                    f"{evidence.source_version_id!r}"
                )

        for assertion in self.assertions:
            for evidence_id in assertion.evidence_ids:
                if evidence_id not in known_evidence_ids:
                    errors.append(
                        f"Assertion {assertion.id!r} references unknown evidence {evidence_id!r}"
                    )
            for premise_id in assertion.premise_ids:
                if premise_id not in assertion_ids:
                    errors.append(
                        f"Assertion {assertion.id!r} references unknown premise {premise_id!r}"
                    )
                if premise_id == assertion.id:
                    errors.append(f"Assertion {assertion.id!r} cannot derive from itself")
            for rule_id in assertion.rule_ids:
                if rule_id not in self.rules:
                    errors.append(
                        f"Assertion {assertion.id!r} references unknown rule {rule_id!r}"
                    )

        revision_times: set[tuple[str, datetime]] = set()
        for revision in self.revisions:
            if revision.assertion_id not in assertion_ids:
                errors.append(
                    f"Revision references unknown assertion {revision.assertion_id!r}"
                )
            key = (revision.assertion_id, revision.recorded_at)
            if key in revision_times:
                errors.append(
                    f"Duplicate revision timestamp for assertion {revision.assertion_id!r}"
                )
            revision_times.add(key)
            for evidence_id in revision.evidence_ids:
                if evidence_id not in known_evidence_ids:
                    errors.append(
                        f"Revision references unknown evidence {evidence_id!r}"
                    )
            for related_id in (*revision.supersedes, *revision.retracts):
                if related_id not in assertion_ids:
                    errors.append(
                        f"Revision references unknown related assertion {related_id!r}"
                    )
                if related_id == revision.assertion_id:
                    errors.append(
                        f"Revision cannot supersede or retract itself: {related_id!r}"
                    )

        # Every normalized Entity type must reference a real concept.
        for eid, e in self.entities.items():
            for type_id in e.all_types:
                if type_id not in self.concepts:
                    errors.append(
                        f"Entity {eid!r}.instanceOf references unknown concept {type_id!r}"
                    )
            for rule_id in e.abnormalFor:
                if rule_id not in self.rules:
                    errors.append(
                        f"Entity {eid!r}.abnormalFor references unknown rule {rule_id!r}"
                    )
            for pa in (*e.hasProperty, *e.lacksProperty):
                if pa.property not in self.properties:
                    errors.append(
                        f"Entity {eid!r} references unknown property {pa.property!r}"
                    )
                if isinstance(pa, WeightedPropertyAssertion):
                    if pa.source_ref not in self.sources:
                        errors.append(
                            f"Entity {eid!r} references unknown source {pa.source_ref!r}"
                        )

        # Rule's antecedent must be a real concept.
        for rid, r in self.rules.items():
            if r.antecedent_concept not in self.concepts:
                errors.append(
                    f"Rule {rid!r}.antecedent_concept references unknown concept "
                    f"{r.antecedent_concept!r}"
                )

        return errors

"""Pydantic models for the KG (Concept, Property, Entity, DefeasibleRule).

See DOCS.md section 2.2.2 for identifier conventions and field semantics.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


_ASP_IDENT = re.compile(r"^[a-z][a-z0-9_]*$")


def _check_ident(value: str, field_name: str) -> str:
    if not _ASP_IDENT.match(value):
        raise ValueError(
            f"{field_name}={value!r} must match {_ASP_IDENT.pattern} "
            "(lowercase letters, digits, underscores; start with letter)"
        )
    return value


class Concept(BaseModel):
    """A class in the taxonomy. subClassOf becomes ASP lift rules."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    subClassOf: list[str] = Field(default_factory=list)
    description: str | None = None

    @field_validator("id")
    @classmethod
    def _id_is_asp_safe(cls, v: str) -> str:
        return _check_ident(v, "Concept.id")

    @field_validator("subClassOf")
    @classmethod
    def _parents_are_asp_safe(cls, v: list[str]) -> list[str]:
        for parent in v:
            _check_ident(parent, "Concept.subClassOf[*]")
        return v


class Property(BaseModel):
    """A property that entities can have/lack."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    description: str | None = None

    @field_validator("id")
    @classmethod
    def _id_is_asp_safe(cls, v: str) -> str:
        return _check_ident(v, "Property.id")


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


class Entity(BaseModel):
    """A concrete entity. abnormalFor lists rules this entity is an exception to."""

    model_config = ConfigDict(extra="forbid")

    id: str
    labels: list[str] = Field(default_factory=list)
    instanceOf: str
    hasProperty: list[PropertyAssertion] = Field(default_factory=list)
    lacksProperty: list[PropertyAssertion] = Field(default_factory=list)
    abnormalFor: list[str] = Field(default_factory=list)
    description: str | None = None

    @field_validator("id")
    @classmethod
    def _id_is_asp_safe(cls, v: str) -> str:
        return _check_ident(v, "Entity.id")

    @field_validator("instanceOf")
    @classmethod
    def _class_is_asp_safe(cls, v: str) -> str:
        return _check_ident(v, "Entity.instanceOf")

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

        # Entity.instanceOf must reference a real concept.
        for eid, e in self.entities.items():
            if e.instanceOf not in self.concepts:
                errors.append(
                    f"Entity {eid!r}.instanceOf references unknown concept {e.instanceOf!r}"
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

        # Rule's antecedent must be a real concept.
        for rid, r in self.rules.items():
            if r.antecedent_concept not in self.concepts:
                errors.append(
                    f"Rule {rid!r}.antecedent_concept references unknown concept "
                    f"{r.antecedent_concept!r}"
                )

        return errors

"""Intermediate Representation produced by M1, consumed by M2 / M3.

Designed to survive the frontend swap (template parser -> fine-tuned LLM):
the shape and semantics are stable; only the path that fills it in changes.

Shapes we support in V1 (a deliberate subset):

  StrictUniversal       all X are Y                 (taxonomy / definition)
                        materializes to:  Y(x) :- X(x).

  DefeasibleUniversal   X (typically) Z             (default rule)
                        materializes to:  Z(x) :- X(x), not ab_marker(x).

  InstanceFact          <name> is a X               (entity instantiation)
                        materializes to:  X(name).

  PropertyFact          <name> has/lacks Y          (property assertion)
                        materializes to:  has_Y(name).  /  lacks_Y(name).

  UngroundedPremise     parsed structure but at least one symbol failed
                        to ground.

  UnrecognizedPremise   no template matched. Surfaces alternatives or
                        suggests rewriting.

Every grounded predicate references a KG node by symbol_id; the
candidates list preserves the top-k near misses so an orchestrator can
disambiguate or escalate.
"""

from __future__ import annotations

from typing import Literal, Union

from pydantic import BaseModel, ConfigDict, Field


class GroundingCandidate(BaseModel):
    """One option for grounding a surface term to a KG node."""
    model_config = ConfigDict(extra="forbid")

    node_id: str
    node_type: Literal["concept", "entity", "property", "defeasible_rule"]
    text: str
    distance: float


class GroundedTerm(BaseModel):
    """A surface term that has been (or attempted to be) grounded."""
    model_config = ConfigDict(extra="forbid")

    surface: str
    symbol_id: str | None
    node_type: Literal["concept", "entity", "property", "defeasible_rule"] | None
    confidence: float
    candidates: list[GroundingCandidate] = Field(default_factory=list)

    @property
    def is_grounded(self) -> bool:
        return self.symbol_id is not None


class Predicate(BaseModel):
    """A predicate applied to a variable / entity, e.g. bird(x), can_fly(x)."""
    model_config = ConfigDict(extra="forbid")

    term: GroundedTerm
    args: list[str]       # ["x"] or ["pingu"]
    negated: bool = False


class StrictUniversal(BaseModel):
    """all X are Y    ==>    Y(x) :- X(x). (no exceptions)"""
    model_config = ConfigDict(extra="forbid")

    form: Literal["strict_universal"] = "strict_universal"
    var: str
    antecedent: Predicate
    consequent: Predicate
    source_text: str
    parse_confidence: float


class DefeasibleUniversal(BaseModel):
    """X (typically) Z    ==>    Z(x) :- X(x), not ab_marker(x)."""
    model_config = ConfigDict(extra="forbid")

    form: Literal["defeasible_universal"] = "defeasible_universal"
    var: str
    antecedent: Predicate
    consequent: Predicate
    rule_id_hint: str | None = None    # if it matches an existing rule
    source_text: str
    parse_confidence: float


class InstanceFact(BaseModel):
    """<name> is a X    ==>    X(name).

    The entity may already exist in the KG (then `existing=True`) or be
    a new individual that should be added.
    """
    model_config = ConfigDict(extra="forbid")

    form: Literal["instance_fact"] = "instance_fact"
    entity: GroundedTerm   # for new entities, symbol_id is None
    concept: Predicate
    source_text: str
    parse_confidence: float


class PropertyFact(BaseModel):
    """<name> has/lacks Y    ==>    has_Y(name).  /  lacks_Y(name)."""
    model_config = ConfigDict(extra="forbid")

    form: Literal["property_fact"] = "property_fact"
    entity: GroundedTerm
    property: GroundedTerm
    polarity: Literal["has", "lacks"]
    source_text: str
    parse_confidence: float


class UngroundedPremise(BaseModel):
    """Structurally parsed but at least one term failed to ground."""
    model_config = ConfigDict(extra="forbid")

    form: Literal["ungrounded"] = "ungrounded"
    template_matched: str          # name of the template that matched
    ungrounded_terms: list[GroundedTerm]  # surface terms with their candidates
    partial_ir: dict | None = None  # what we managed to extract, for debugging
    source_text: str


class UnrecognizedPremise(BaseModel):
    """No template matched -- the agent should rephrase or escalate."""
    model_config = ConfigDict(extra="forbid")

    form: Literal["unrecognized"] = "unrecognized"
    source_text: str
    hint: str | None = None


IR = Union[
    StrictUniversal,
    DefeasibleUniversal,
    InstanceFact,
    PropertyFact,
    UngroundedPremise,
    UnrecognizedPremise,
]

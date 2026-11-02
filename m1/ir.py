"""IR Pydantic models produced by M1 and consumed by M2/M3. See DOCS.md 2.3.1."""

from __future__ import annotations

from typing import Literal, Union

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class GraphEvidence(BaseModel):
    """One typed KG edge used to support a grounding decision."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    relation_type: str = Field(
        validation_alias=AliasChoices("relation_type", "relation")
    )
    source_id: str = Field(
        validation_alias=AliasChoices("source_id", "source", "from_id")
    )
    target_id: str = Field(
        validation_alias=AliasChoices("target_id", "target", "to_id")
    )

    @property
    def relation(self) -> str:
        return self.relation_type

    @property
    def source(self) -> str:
        return self.source_id

    @property
    def target(self) -> str:
        return self.target_id


# Friendly name for callers that treat the records as grounding evidence.
GroundingEvidence = GraphEvidence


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
    graph_evidence: list[GraphEvidence] = Field(
        default_factory=list,
        validation_alias=AliasChoices("graph_evidence", "evidence"),
    )

    @property
    def evidence(self) -> list[GraphEvidence]:
        """Backward/ergonomic alias for ``graph_evidence``."""
        return self.graph_evidence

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

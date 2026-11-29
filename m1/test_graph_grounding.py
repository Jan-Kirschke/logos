from __future__ import annotations

from pathlib import Path

from m3.schema import (
    Concept,
    DefeasibleRule,
    Entity,
    KnowledgeGraph,
    Property,
    PropertyAssertion,
)

from .grounder import Grounder, GrounderConfig
from .ir import DefeasibleUniversal, GroundedTerm, InstanceFact, PropertyFact
from .parser import Parser

_DEFAULT_GROUNDER_CONFIG = GrounderConfig()


def _grounder() -> Grounder:
    kg = KnowledgeGraph(
        concepts={
            "bird": Concept(id="bird", label="Bird"),
            "sparrow": Concept(id="sparrow", label="Sparrow", subClassOf=["bird"]),
            "mammal": Concept(id="mammal", label="Mammal"),
        },
        properties={
            "flight_ability": Property(id="flight_ability", label="flight ability"),
            "queried": Property(id="queried", label="queried property"),
        },
        entities={
            "pingu": Entity(
                id="pingu",
                labels=["Pingu"],
                instanceOf="bird",
                hasProperty=[PropertyAssertion(property="queried")],
            ),
            "tweety": Entity(id="tweety", labels=["Tweety"], instanceOf="sparrow"),
        },
        rules={
            "birds_fly": DefeasibleRule(
                id="birds_fly",
                antecedent_concept="bird",
                ab_marker="ab_fly",
                consequent_predicate="can_fly",
            ),
            "mammals_fly": DefeasibleRule(
                id="mammals_fly",
                antecedent_concept="mammal",
                ab_marker="ab_mammal_fly",
                consequent_predicate="can_fly",
            ),
        },
    )
    grounder = Grounder.__new__(Grounder)
    grounder.project_root = Path(".")
    grounder._kg = kg
    grounder._lexicon = {}
    grounder._lexicon_text = {}
    for cid, concept in kg.concepts.items():
        grounder._add_lexicon(cid, cid, "concept")
        grounder._add_lexicon(concept.label, cid, "concept")
    for pid, prop in kg.properties.items():
        grounder._add_lexicon(pid, pid, "property")
        grounder._add_lexicon(prop.label, pid, "property")
    for eid, entity in kg.entities.items():
        grounder._add_lexicon(eid, eid, "entity")
        for label in entity.labels:
            grounder._add_lexicon(label, eid, "entity")
    for rid, rule in kg.rules.items():
        grounder._add_lexicon(rid, rid, "defeasible_rule")
        grounder._add_lexicon(rule.consequent_predicate, rid, "defeasible_rule")
        grounder._add_lexicon(
            rule.consequent_predicate.replace("_", " "), rid, "defeasible_rule"
        )
    return grounder


def test_alte_grounded_term_daten_bleiben_lesbar() -> None:
    term = GroundedTerm.model_validate(
        {
            "surface": "bird",
            "symbol_id": "bird",
            "node_type": "concept",
            "confidence": 1.0,
            "candidates": [],
        }
    )
    assert term.graph_evidence == []


def test_lexikon_kollision_bleibt_ungrounded() -> None:
    grounder = _grounder()
    grounder._add_lexicon("shared", "bird", "concept")
    grounder._add_lexicon("shared", "pingu", "entity")

    term = grounder.ground("shared")

    assert term.symbol_id is None
    assert {(candidate.node_id, candidate.node_type) for candidate in term.candidates} == {
        ("bird", "concept"),
        ("pingu", "entity"),
    }
    assert grounder.ground("bird").symbol_id == "bird"


def test_graph_evidence_resolves_rule_collision_in_direction() -> None:
    grounder = _grounder()
    context = GroundedTerm(
        surface="Pingu", symbol_id="pingu", node_type="entity", confidence=1.0
    )

    term = grounder.ground("can fly", context=[context])

    assert term.symbol_id == "birds_fly"
    assert {(record.relation_type, record.source_id, record.target_id) for record in term.graph_evidence} == {
        ("InstanceOf", "pingu", "bird"),
        ("AntecedentOf", "bird", "birds_fly"),
        ("Consequent", "birds_fly", "can_fly"),
    }


def test_context_workspace_entities_are_used_as_grounding_context() -> None:
    from types import SimpleNamespace

    grounder = _grounder()
    workspace = SimpleNamespace(entity_ids=["pingu"])

    term = grounder.ground("can fly", context_workspace=workspace)

    assert term.symbol_id == "birds_fly"


def test_gleiche_graph_evidenz_bleibt_ungrounded() -> None:
    grounder = _grounder()
    grounder._kg.rules["birds_fly_copy"] = DefeasibleRule(
        id="birds_fly_copy",
        antecedent_concept="bird",
        ab_marker="ab_fly_copy",
        consequent_predicate="can_fly",
    )
    grounder._add_lexicon("can fly", "birds_fly_copy", "defeasible_rule")
    context = GroundedTerm(
        surface="Pingu", symbol_id="pingu", node_type="entity", confidence=1.0
    )

    term = grounder.ground("can fly", context=[context])

    assert term.symbol_id is None
    assert {candidate.node_id for candidate in term.candidates} == {
        "birds_fly",
        "birds_fly_copy",
        "mammals_fly",
    }


def test_taxonomy_path_is_directed_and_typed() -> None:
    grounder = _grounder()
    context = GroundedTerm(
        surface="Tweety", symbol_id="tweety", node_type="entity", confidence=1.0
    )
    concept_candidate = grounder._exact_candidates("bird", GrounderConfig())[0]
    evidence = grounder.graph_compatibility(context, concept_candidate)
    assert [record.relation_type for record in evidence] == [
        "InstanceOf",
        "SubClassOf",
    ]

    rule_candidate = next(
        candidate
        for candidate in grounder._exact_candidates("can fly", GrounderConfig())
        if candidate.node_id == "birds_fly"
    )
    evidence = grounder.graph_compatibility(context, rule_candidate)
    assert [record.relation_type for record in evidence] == [
        "InstanceOf",
        "SubClassOf",
        "AntecedentOf",
        "Consequent",
    ]
    assert grounder._taxonomy_path("bird", "sparrow") is None


def test_multiple_entity_types_provide_existing_grounding_evidence() -> None:
    grounder = _grounder()
    grounder._kg.entities["pingu"].types = ["bird", "mammal"]
    context = GroundedTerm(
        surface="Pingu", symbol_id="pingu", node_type="entity", confidence=1.0
    )
    candidate = grounder._exact_candidates("mammal", GrounderConfig())[0]

    evidence = grounder.graph_compatibility(context, candidate)

    assert [record.relation_type for record in evidence] == ["InstanceOf"]
    assert evidence[0].target_id == "mammal"


def test_alias_normalization_keeps_exact_grounding_policy() -> None:
    grounder = _grounder()

    term = grounder.ground("  ＰＩＮＧＵ  ", GrounderConfig(node_type_filter="entity"))

    assert term.symbol_id == "pingu"
    assert term.confidence == 1.0


def test_graph_support_beats_higher_similarity(monkeypatch) -> None:
    grounder = _grounder()
    grounder._lance = _FakeLance(
        [
            {"node_id": "mammals_fly", "node_type": "defeasible_rule", "text": "mammal", "_distance": 0.1},
            {"node_id": "birds_fly", "node_type": "defeasible_rule", "text": "bird", "_distance": 0.3},
        ]
    )
    monkeypatch.setattr("m1.grounder.embed_texts", lambda _: [[0.0]])
    context = GroundedTerm(
        surface="Pingu", symbol_id="pingu", node_type="entity", confidence=1.0
    )

    term = grounder.ground("semantic predicate", context=[context])

    assert term.symbol_id == "birds_fly"
    assert term.confidence == 0.85


def test_ohne_kontext_bleibt_similarity_policy_erhalten(monkeypatch) -> None:
    grounder = _grounder()
    grounder._lance = _FakeLance(
        [
            {"node_id": "mammals_fly", "node_type": "defeasible_rule", "text": "mammal", "_distance": 0.1},
            {"node_id": "birds_fly", "node_type": "defeasible_rule", "text": "bird", "_distance": 0.3},
        ]
    )
    monkeypatch.setattr("m1.grounder.embed_texts", lambda _: [[0.0]])

    term = grounder.ground("semantic predicate")

    assert term.symbol_id == "mammals_fly"


def test_mindestkonfidenz_liefert_kandidaten_statt_treffer(monkeypatch) -> None:
    grounder = _grounder()
    grounder._lance = _FakeLance(
        [{"node_id": "birds_fly", "node_type": "defeasible_rule", "text": "bird", "_distance": 1.2}]
    )
    monkeypatch.setattr("m1.grounder.embed_texts", lambda _: [[0.0]])

    term = grounder.ground("semantic predicate")

    assert term.symbol_id is None
    assert term.confidence == 0.4
    assert [candidate.node_id for candidate in term.candidates] == ["birds_fly"]


def test_property_assertion_is_not_grounding_evidence(monkeypatch) -> None:
    grounder = _grounder()
    grounder._lance = _FakeLance(
        [{"node_id": "queried", "node_type": "property", "text": "queried", "_distance": 0.2}]
    )
    monkeypatch.setattr("m1.grounder.embed_texts", lambda _: [[0.0]])
    context = GroundedTerm(
        surface="Pingu", symbol_id="pingu", node_type="entity", confidence=1.0
    )

    term = grounder.ground("not-an-exact-label", context=[context])

    assert term.symbol_id is None
    assert term.graph_evidence == []
    assert term.candidates[0].node_id == "queried"


def test_parser_reicht_vorherige_terme_als_kontext_weiter() -> None:
    grounder = _RecordingGrounder()
    parser = Parser(grounder)  # type: ignore[arg-type]

    universal = parser.parse("Birds can fly")
    assert isinstance(universal, DefeasibleUniversal)
    assert grounder.calls[1][2][0].symbol_id == "bird"

    grounder.calls.clear()
    instance = parser.parse("Tweety is a sparrow")
    assert isinstance(instance, InstanceFact)
    assert grounder.calls[1][2][0].symbol_id == "pingu"

    grounder.calls.clear()
    property_fact = parser.parse("Pingu has queried property")
    assert isinstance(property_fact, PropertyFact)
    assert grounder.calls[1][2][0].symbol_id == "pingu"


class _RecordingGrounder:
    def __init__(self) -> None:
        self.calls: list[tuple[str, GrounderConfig, list[GroundedTerm] | None]] = []

    def ground(
        self,
        surface: str,
        config: GrounderConfig = _DEFAULT_GROUNDER_CONFIG,
        context: list[GroundedTerm] | None = None,
    ) -> GroundedTerm:
        self.calls.append((surface, config, context))
        lower = surface.lower()
        if config.node_type_filter == "entity":
            node_id, node_type = "pingu", "entity"
        elif config.node_type_filter == "concept":
            node_id, node_type = "sparrow", "concept"
        elif config.node_type_filter == "property":
            node_id, node_type = "queried", "property"
        elif lower in {"bird", "birds"}:
            node_id, node_type = "bird", "concept"
        else:
            node_id, node_type = "birds_fly", "defeasible_rule"
        return GroundedTerm(
            surface=surface,
            symbol_id=node_id,
            node_type=node_type,  # type: ignore[arg-type]
            confidence=1.0,
        )


class _FakeLance:
    def __init__(self, hits: list[dict]) -> None:
        self.hits = hits

    def search(self, _vector):
        return _FakeQuery(self.hits)


class _FakeQuery:
    def __init__(self, hits: list[dict]) -> None:
        self.hits = hits

    def where(self, _expression: str):
        return self

    def limit(self, _count: int):
        return self

    def select(self, _columns: list[str]):
        return self

    def to_list(self) -> list[dict]:
        return self.hits

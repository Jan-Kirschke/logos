"""Vertragstests für typisierte, relationsgeprüfte Aussagen."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from m3.schema import (
    Assertion,
    AssertionCondition,
    AssertionRevision,
    BooleanValue,
    Concept,
    DateBoundary,
    DatePoint,
    DefeasibleRule,
    Entity,
    EntityValue,
    EvidenceReference,
    IntervalValidity,
    KnowledgeGraph,
    MeasurementValue,
    Property,
    Source,
    SourceVersion,
    TimelessValidity,
    UnspecifiedValidity,
    assertion_comparison_key,
    assertion_id,
    normalize_alias,
    source_version_id,
)


@pytest.fixture
def typed_kg() -> KnowledgeGraph:
    return KnowledgeGraph(
        concepts={
            "animal": Concept(id="animal", label="Animal"),
            "insect": Concept(id="insect", label="Insect", subClassOf=["animal"]),
            "mammal": Concept(id="mammal", label="Mammal", subClassOf=["animal"]),
        },
        properties={
            "flight_ability": Property(
                id="flight_ability", label="flight ability", subject_types=["animal"]
            ),
            "eats": Property(
                id="eats",
                label="eats",
                subject_types=["animal"],
                object_type="entity",
                object_types=["animal"],
                cardinality="many",
            ),
            "body_mass": Property(
                id="body_mass",
                label="body mass",
                subject_types=["animal"],
                object_type="measurement",
                unit_ids=["kilogram"],
                cardinality="one",
            ),
            "ambient_temperature": Property(
                id="ambient_temperature",
                label="ambient temperature",
                subject_types=["animal"],
                object_type="measurement",
                unit_ids=["celsius"],
            ),
        },
        entities={
            "bee": Entity(id="bee", labels=["Bee"], instanceOf="insect"),
            "mouse": Entity(id="mouse", labels=["Mouse"], instanceOf="mammal"),
        },
    )


def test_assertions_preserve_boolean_entity_measurement_polarity_and_conditions(typed_kg):
    assertions = [
        Assertion(
            subject="bee",
            predicate="flight_ability",
            object=BooleanValue(value=True),
            polarity="negative",
        ),
        Assertion(
            subject="bee",
            predicate="eats",
            object=EntityValue(entity_id="mouse"),
            polarity="positive",
        ),
        Assertion(
            subject="bee",
            predicate="body_mass",
            object=MeasurementValue(value=0.01, unit_id="kilogram"),
            conditions=[
                AssertionCondition(
                    key="ambient_temperature",
                    value=MeasurementValue(value=20, unit_id="celsius"),
                )
            ],
        ),
    ]

    assert typed_kg.validate_assertions(assertions) == []
    assert assertions[0].polarity == "negative"
    assert assertions[1].object == EntityValue(entity_id="mouse")
    assert assertions[2].object == MeasurementValue(value=0.01, unit_id="kilogram")
    assert assertions[2].conditions[0].value == MeasurementValue(
        value=20, unit_id="celsius"
    )


def test_assertions_reject_invalid_value_types_and_identifiers(typed_kg):
    with pytest.raises(ValidationError):
        BooleanValue(value="false")
    with pytest.raises(ValidationError):
        EntityValue(entity_id="Not an ASP identifier")
    with pytest.raises(ValidationError):
        MeasurementValue(value="1.5", unit_id="kilogram")
    with pytest.raises(ValidationError):
        MeasurementValue(value=1.5, unit_id="Kilograms")

    invalid_type = Assertion(
        subject="bee",
        predicate="flight_ability",
        object=EntityValue(entity_id="mouse"),
    )
    errors = typed_kg.validate_assertions([invalid_type])
    assert any("expects 'boolean'" in error for error in errors)


def test_assertions_validate_entity_unit_condition_and_relation_references(typed_kg):
    invalid = [
        Assertion(
            subject="missing_entity",
            predicate="flight_ability",
            object=BooleanValue(value=True),
        ),
        Assertion(
            subject="bee",
            predicate="missing_relation",
            object=BooleanValue(value=True),
        ),
        Assertion(
            subject="bee",
            predicate="eats",
            object=EntityValue(entity_id="missing_entity"),
        ),
        Assertion(
            subject="bee",
            predicate="body_mass",
            object=MeasurementValue(value=1.0, unit_id="celsius"),
        ),
        Assertion(
            subject="bee",
            predicate="body_mass",
            object=MeasurementValue(value=1.0, unit_id="kilogram"),
            conditions=[
                AssertionCondition(
                    key="missing_relation", value=BooleanValue(value=True)
                )
            ],
        ),
    ]

    errors = typed_kg.validate_assertions(invalid)
    assert len(errors) == 5
    assert any("unknown subject" in error for error in errors)
    assert any("unknown relation" in error for error in errors)
    assert any("unknown entity object" in error for error in errors)
    assert any("unit" in error for error in errors)
    assert any("unknown condition relation" in error for error in errors)


def test_stable_assertion_ids_normalize_condition_order_but_keep_conditions_distinct(typed_kg):
    first = Assertion(
        subject="bee",
        predicate="body_mass",
        object=MeasurementValue(value=0.01, unit_id="kilogram"),
        conditions=[
            AssertionCondition(key="ambient_temperature", value=MeasurementValue(value=20, unit_id="celsius")),
            AssertionCondition(key="flight_ability", value=BooleanValue(value=True)),
        ],
    )
    same = Assertion(
        subject="bee",
        predicate="body_mass",
        object=MeasurementValue(value=0.01, unit_id="kilogram"),
        conditions=list(reversed(first.conditions)),
    )
    different = Assertion(
        subject="bee",
        predicate="body_mass",
        object=MeasurementValue(value=0.01, unit_id="kilogram"),
        conditions=[AssertionCondition(
            key="ambient_temperature", value=MeasurementValue(value=25, unit_id="celsius")
        )],
    )

    duplicate_condition = Assertion(
        subject="bee",
        predicate="body_mass",
        object=MeasurementValue(value=0.01, unit_id="kilogram"),
        conditions=[first.conditions[0], first.conditions[0], first.conditions[1]],
    )

    assert assertion_id(first) == assertion_id(same) == first.id
    assert assertion_id(first) == assertion_id(duplicate_condition)
    assert assertion_id(first) != assertion_id(different)


def test_conflict_keys_respect_polarity_cardinality_and_alias_normalization(typed_kg):
    positive = Assertion(
        subject="bee", predicate="eats", object=EntityValue(entity_id="mouse")
    )
    negative_same = Assertion(
        subject="bee", predicate="eats", object=EntityValue(entity_id="mouse"), polarity="negative"
    )
    negative_other = Assertion(
        subject="bee", predicate="eats", object=EntityValue(entity_id="bee"), polarity="negative"
    )

    assert assertion_comparison_key(positive, "many") == assertion_comparison_key(
        negative_same, "many"
    )
    assert assertion_comparison_key(positive, "many") != assertion_comparison_key(
        negative_other, "many"
    )
    assert assertion_comparison_key(positive, "one") == assertion_comparison_key(
        negative_other, "one"
    )
    temporal = Assertion(
        subject="bee",
        predicate="eats",
        object=EntityValue(entity_id="mouse"),
        validity=IntervalValidity(
            valid_from=DateBoundary(state="open"), valid_to=DateBoundary(state="open")
        ),
    )
    assert assertion_comparison_key(positive, "many") == assertion_comparison_key(
        temporal, "many"
    )
    assert positive.id != temporal.id
    assert normalize_alias("  Ａpis   Mellifera ") == "apis mellifera"


def test_wikidata_item_and_property_ids_are_preserved_and_validated():
    concept = Concept(id="animal", label="Animal", external_ids={"wikidata": "Q729"})
    relation = Property(
        id="eats", label="eats", object_type="entity", object_types=["animal"],
        external_ids={"wikidata": "P1542"},
    )
    entity = Entity(
        id="bee", instanceOf="animal", external_ids={"wikidata": "Q123"}
    )
    assert concept.external_ids["wikidata"] == "Q729"
    assert relation.external_ids["wikidata"] == "P1542"
    assert entity.external_ids["wikidata"] == "Q123"
    with pytest.raises(ValidationError):
        Concept(id="animal", label="Animal", external_ids={"wikidata": "P729"})
    with pytest.raises(ValidationError):
        Property(id="eats", label="eats", external_ids={"wikidata": "Q1542"})
    kg = KnowledgeGraph(
        properties={"eats": relation},
        concepts={"animal": concept},
        entities={
            "bee": entity,
            "another_bee": Entity(
                id="another_bee", instanceOf="animal", external_ids={"wikidata": "Q123"}
            ),
        },
    )
    assert any("Duplicate Wikidata entity id" in error for error in kg.validate_references())


def test_validity_states_preserve_unknown_time_precision_and_half_open_bounds():
    unknown = Assertion(
        subject="bee", predicate="flight_ability", object=BooleanValue(value=True)
    )
    timeless = Assertion(
        subject="bee",
        predicate="flight_ability",
        object=BooleanValue(value=True),
        validity=TimelessValidity(),
    )
    interval = Assertion(
        subject="bee",
        predicate="flight_ability",
        object=BooleanValue(value=True),
        validity=IntervalValidity(
            valid_from=DateBoundary(
                state="date", value=DatePoint(value="2020-03-01", precision="day")
            ),
            valid_to=DateBoundary(
                state="date", value=DatePoint(value="2020-04-01", precision="day")
            ),
        ),
    )

    assert isinstance(unknown.validity, UnspecifiedValidity)
    assert unknown.is_valid_at(DatePoint(value="2020-03-15", precision="day")) is None
    assert timeless.is_valid_at(DatePoint(value="2020-03-15", precision="day")) is True
    assert interval.is_valid_at(DatePoint(value="2020-03-01", precision="day")) is True
    assert interval.is_valid_at(DatePoint(value="2020-03-31", precision="day")) is True
    assert interval.is_valid_at(DatePoint(value="2020-04-01", precision="day")) is False


def test_unknown_and_open_interval_boundaries_are_not_conflated():
    interval = IntervalValidity(
        valid_from=DateBoundary(state="open"),
        valid_to=DateBoundary(
            state="date", value=DatePoint(value="2020", precision="year")
        ),
    )
    partly_unknown = IntervalValidity(
        valid_from=DateBoundary(state="unknown"),
        valid_to=DateBoundary(state="open"),
    )

    assert interval.contains(DatePoint(value="2019-06-01", precision="day")) is True
    assert interval.contains(DatePoint(value="2021-01-01", precision="day")) is False
    assert partly_unknown.contains(DatePoint(value="2020-01-01", precision="day")) is None
    assert interval.contains(DatePoint(value="2020", precision="year")) is None
    assert interval.contains(DatePoint(value="2021", precision="year")) is False


def test_date_precision_and_interval_order_are_validated():
    with pytest.raises(ValidationError):
        DatePoint(value="2020-02-30", precision="day")
    with pytest.raises(ValidationError):
        DatePoint(value="2020-03", precision="year")
    with pytest.raises(ValidationError):
        IntervalValidity(
            valid_from=DateBoundary(
                state="date", value=DatePoint(value="2021-01-01", precision="day")
            ),
            valid_to=DateBoundary(
                state="date", value=DatePoint(value="2020-12-31", precision="day")
            ),
        )


def test_historical_knowledge_view_keeps_late_discovery_and_correction_separate():
    valid_earlier = Assertion(
        subject="bee",
        predicate="flight_ability",
        object=BooleanValue(value=True),
        validity=IntervalValidity(
            valid_from=DateBoundary(
                state="date", value=DatePoint(value="2020", precision="year")
            ),
            valid_to=DateBoundary(state="open"),
        ),
    )
    corrected = Assertion(
        subject="bee",
        predicate="flight_ability",
        object=BooleanValue(value=False),
    )
    revisions = [
        AssertionRevision(
            assertion_id=valid_earlier.id,
            recorded_at=datetime(2026, 1, 1, tzinfo=UTC),
            decision="accepted",
            reason="Erst 2026 aufgenommen; Gültigkeit ab 2020 belegt.",
        ),
        AssertionRevision(
            assertion_id=corrected.id,
            recorded_at=datetime(2027, 1, 1, tzinfo=UTC),
            decision="accepted",
            reason="Korrektur nach Prüfung.",
            supersedes=[valid_earlier.id],
        ),
    ]
    kg = KnowledgeGraph(
        concepts={"animal": Concept(id="animal", label="Animal")},
        properties={"flight_ability": Property(id="flight_ability", label="flight")},
        entities={"bee": Entity(id="bee", instanceOf="animal")},
        assertions=[valid_earlier, corrected],
        revisions=revisions,
    )
    before_discovery = datetime(2025, 12, 31, tzinfo=UTC)
    before_correction = datetime(2026, 6, 1, tzinfo=UTC)
    after_correction = datetime(2027, 6, 1, tzinfo=UTC)

    assert kg.assertions_as_known_at(before_discovery) == []
    assert kg.assertions_as_known_at(before_correction) == [valid_earlier]
    assert kg.assertions_as_known_at(after_correction) == [corrected]
    assert valid_earlier.is_valid_at(DatePoint(value="2021", precision="year")) is True
    assert valid_earlier.id != corrected.id


def test_source_versions_evidence_and_derivations_remain_addressable():
    old_source = Source(
        id="paper_source",
        type="academic_paper",
        title="Original title",
        publish_date="2024-01-01",
        retrieved_date="2025-01-01",
        version="v1",
    )
    old_version = SourceVersion(source=old_source)
    new_source = Source(
        id="paper_source",
        type="academic_paper",
        title="Corrected title",
        publish_date="2024-01-01",
        retrieved_date="2026-01-01",
        version="v2",
    )
    current_version = SourceVersion(source=new_source)
    wikidata_source = Source(
        id="wikidata_snapshot",
        type="database",
        title="Wikidata snapshot",
        publish_date="2026-01-01",
        retrieved_date="2026-01-01",
        version="2026-01",
    )
    wikidata_version = SourceVersion(source=wikidata_source)

    direct = EvidenceReference(
        origin="publication",
        source_version_id=old_version.id,
        work_id=" DOI:10.1234/ABC ",
        passage="A bee flies.",
        start_offset=0,
        end_offset=12,
    )
    via_wikidata = EvidenceReference(
        origin="wikidata",
        source_version_id=wikidata_version.id,
        work_id="doi:10.1234/abc",
        external_statement_id="Q123$statement456",
    )
    assert direct.id != via_wikidata.id
    assert direct.independence_key == via_wikidata.independence_key == "doi:10.1234/abc"
    assert old_version.id == source_version_id("paper_source", "v1")
    old_source.title = "Mutated current object"
    assert old_version.source.title == "Original title"

    premise = Assertion(
        subject="bee", predicate="flight_ability", object=BooleanValue(value=True)
    )
    derived = Assertion(
        subject="bee",
        predicate="eats",
        object=EntityValue(entity_id="mouse"),
        evidence_ids=[direct.id, via_wikidata.id],
        premise_ids=[premise.id],
        rule_ids=["eat_rule"],
    )
    recorded_at = datetime(2026, 2, 1, tzinfo=UTC)
    kg = KnowledgeGraph(
        concepts={"animal": Concept(id="animal", label="Animal")},
        properties={
            "flight_ability": Property(id="flight_ability", label="flight"),
            "eats": Property(
                id="eats",
                label="eats",
                object_type="entity",
                object_types=["animal"],
                cardinality="many",
            ),
        },
        entities={
            "bee": Entity(id="bee", instanceOf="animal"),
            "mouse": Entity(id="mouse", instanceOf="animal"),
        },
        rules={
            "eat_rule": DefeasibleRule(
                id="eat_rule",
                antecedent_concept="animal",
                ab_marker="ab_eat_rule",
                consequent_predicate="eats",
            )
        },
        sources={"paper_source": new_source, "wikidata_snapshot": wikidata_source},
        source_versions=[old_version, current_version, wikidata_version],
        evidence=[direct, via_wikidata],
        assertions=[premise, derived],
        revisions=[
            AssertionRevision(
                assertion_id=premise.id,
                recorded_at=recorded_at,
                decision="accepted",
                reason="Premise reviewed.",
            ),
            AssertionRevision(
                assertion_id=derived.id,
                recorded_at=recorded_at,
                decision="accepted",
                reason="Derived from the reviewed premise and both evidence routes.",
                evidence_ids=[direct.id, via_wikidata.id],
            ),
        ],
    )

    assert kg.validate_references() == []
    assert kg.assertions_as_known_at(recorded_at) == sorted(
        [premise, derived], key=lambda item: item.id
    )
    assert kg.evidence[0].source_version_id == old_version.id
    assert old_version.source.title == "Original title"


def test_evidence_offsets_must_identify_the_exact_passage():
    with pytest.raises(ValidationError, match="exact passage length"):
        EvidenceReference(
            origin="publication",
            source_version_id="source_version_123456789012345678901234",
            work_id="doi:10.1234/abc",
            passage="bee flies",
            start_offset=4,
            end_offset=20,
        )


def test_revision_timestamps_must_be_timezone_aware():
    with pytest.raises(ValidationError):
        AssertionRevision(
            assertion_id="assertion_123456789012345678901234",
            recorded_at=datetime(2026, 1, 1),
            decision="accepted",
        )


def test_property_signature_rejects_invalid_cardinality_and_units():
    with pytest.raises(ValidationError):
        Property(
            id="body_mass",
            label="body mass",
            object_type="measurement",
            unit_ids=["kilograms"],
            cardinality="some",
        )
    with pytest.raises(ValidationError):
        Property(
            id="body_mass",
            label="body mass",
            object_type="measurement",
            unit_ids=["invalid unit"],
        )

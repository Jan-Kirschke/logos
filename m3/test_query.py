from __future__ import annotations

from datetime import UTC, datetime

import pytest

from m3 import tools
from m3.query import query_assertions
from m3.schema import (
    Assertion,
    AssertionCondition,
    AssertionRevision,
    BooleanValue,
    Concept,
    DateBoundary,
    DatePoint,
    Entity,
    EntityValue,
    IntervalValidity,
    KnowledgeGraph,
    MeasurementValue,
    Property,
    TimelessValidity,
)


def _kg(assertions: list[Assertion]) -> KnowledgeGraph:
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
            "body_mass": Property(
                id="body_mass",
                label="body mass",
                object_type="measurement",
                unit_ids=["kilogram"],
            ),
        },
        entities={
            "bee": Entity(id="bee", labels=["Bee"], instanceOf="animal"),
            "mouse": Entity(id="mouse", labels=["Mouse"], instanceOf="animal"),
        },
        assertions=assertions,
    )
    assert kg.validate_references() == []
    return kg


def _flight(polarity: str = "positive") -> Assertion:
    return Assertion(
        subject="bee",
        predicate="flight_ability",
        object=BooleanValue(value=True),
        polarity=polarity,
        validity=TimelessValidity(),
    )


def test_direct_query_distinguishes_four_truth_states_without_closed_world_negation():
    positive = _flight()
    negative = _flight("negative")
    cases = [
        (_kg([positive]), "confirmed", True),
        (_kg([negative]), "refuted", False),
        (_kg([positive, negative]), "conflicted", None),
        (_kg([]), "unknown", None),
    ]

    for kg, expected_status, expected_holds in cases:
        result = query_assertions(kg, subject="bee", predicate="flight_ability")
        assert result.truth_status == expected_status
        assert result.holds is expected_holds


def test_context_id_is_optional_and_round_trips_in_structured_query():
    kg = _kg([_flight()])

    legacy = query_assertions(kg, subject="bee", predicate="flight_ability")
    contextual = query_assertions(
        kg, subject="bee", predicate="flight_ability", context_id="ctx_123"
    )

    assert legacy.context_id is None
    assert contextual.context_id == "ctx_123"
    assert contextual.model_dump(mode="json")["context_id"] == "ctx_123"


def test_query_filters_by_typed_object_and_returns_source_provenance():
    assertion = Assertion(
        subject="bee",
        predicate="eats",
        object=EntityValue(entity_id="mouse"),
        polarity="positive",
    )
    kg = _kg([assertion])

    result = query_assertions(
        kg,
        subject="bee",
        predicate="eats",
        object=EntityValue(entity_id="mouse"),
    )

    assert result.truth_status == "confirmed"
    assert result.positive_assertions == [assertion]
    assert query_assertions(
        kg,
        subject="bee",
        predicate="eats",
        object=EntityValue(entity_id="bee"),
    ).truth_status == "unknown"
    with pytest.raises(ValueError, match="must be 'entity'"):
        query_assertions(
            kg,
            subject="bee",
            predicate="eats",
            object=BooleanValue(value=True),
        )


def test_conditions_and_validity_must_match_the_requested_scope():
    scoped = Assertion(
        subject="bee",
        predicate="eats",
        object=EntityValue(entity_id="mouse"),
        conditions=[
            AssertionCondition(key="flight_ability", value=BooleanValue(value=True))
        ],
        validity=IntervalValidity(
            valid_from=DateBoundary(
                state="date", value=DatePoint(value="2020-01-01", precision="day")
            ),
            valid_to=DateBoundary(
                state="date", value=DatePoint(value="2021-01-01", precision="day")
            ),
        ),
    )
    kg = _kg([scoped])

    general = query_assertions(
        kg,
        subject="bee",
        predicate="eats",
        object=EntityValue(entity_id="mouse"),
    )
    wrong_condition = query_assertions(
        kg,
        subject="bee",
        predicate="eats",
        object=EntityValue(entity_id="mouse"),
        conditions=[
            AssertionCondition(key="flight_ability", value=BooleanValue(value=False))
        ],
        valid_at=DatePoint(value="2020", precision="year"),
    )
    matching = query_assertions(
        kg,
        subject="bee",
        predicate="eats",
        object=EntityValue(entity_id="mouse"),
        conditions=[
            AssertionCondition(key="flight_ability", value=BooleanValue(value=True))
        ],
        valid_at=DatePoint(value="2020", precision="year"),
    )
    outside = query_assertions(
        kg,
        subject="bee",
        predicate="eats",
        object=EntityValue(entity_id="mouse"),
        conditions=[
            AssertionCondition(key="flight_ability", value=BooleanValue(value=True))
        ],
        valid_at=DatePoint(value="2022", precision="year"),
    )

    assert general.truth_status == "unknown"
    assert general.scoped_assertions[0].reason == "conditions_required"
    assert wrong_condition.truth_status == "unknown"
    assert matching.truth_status == "confirmed"
    assert outside.truth_status == "unknown"
    assert outside.scoped_assertions[0].reason == "validity_outside_requested_time"


def test_unspecified_validity_does_not_confirm_an_explicit_date_query():
    assertion = Assertion(
        subject="bee",
        predicate="body_mass",
        object=MeasurementValue(value=0.01, unit_id="kilogram"),
    )
    result = query_assertions(
        _kg([assertion]),
        subject="bee",
        predicate="body_mass",
        object=MeasurementValue(value=0.01, unit_id="kilogram"),
        valid_at=DatePoint(value="2020", precision="year"),
    )

    assert result.truth_status == "unknown"
    assert result.scoped_assertions[0].reason == "validity_unspecified"


def test_known_at_uses_historical_revision_without_rewriting_current_knowledge():
    earlier = _flight()
    correction = Assertion(
        subject="bee",
        predicate="flight_ability",
        object=BooleanValue(value=True),
        polarity="negative",
        validity=TimelessValidity(),
    )
    first_time = datetime(2025, 1, 1, tzinfo=UTC)
    correction_time = datetime(2026, 1, 1, tzinfo=UTC)
    kg = _kg([earlier, correction]).model_copy(
        update={
            "revisions": [
                AssertionRevision(
                    assertion_id=earlier.id,
                    recorded_at=first_time,
                    decision="accepted",
                    reason="Initially reviewed.",
                ),
                AssertionRevision(
                    assertion_id=correction.id,
                    recorded_at=correction_time,
                    decision="accepted",
                    reason="Correction supersedes the earlier assessment.",
                    supersedes=[earlier.id],
                ),
            ]
        }
    )

    then = query_assertions(
        kg, subject="bee", predicate="flight_ability", known_at=first_time
    )
    now = query_assertions(
        kg, subject="bee", predicate="flight_ability", known_at=correction_time
    )

    assert then.truth_status == "confirmed"
    assert then.positive_assertions == [earlier]
    assert now.truth_status == "refuted"
    assert now.negative_assertions == [correction]


def test_tool_serializes_structured_query_status_and_rejects_bad_time(monkeypatch):
    assertion = _flight()
    kg = _kg([assertion])
    kg.revisions.append(
        AssertionRevision(
            assertion_id=assertion.id,
            recorded_at=datetime(2025, 1, 1, tzinfo=UTC),
            decision="accepted",
            reason="Reviewed.",
        )
    )
    monkeypatch.setattr(tools, "_kg", lambda: kg)

    result = tools.query_assertions(
        "bee",
        "flight_ability",
        object_value={"kind": "boolean", "value": True},
        known_at="2025-01-01T00:00:00Z",
        valid_at={"value": "2020", "precision": "year"},
    )
    invalid = tools.query_assertions(
        "bee", "flight_ability", known_at="2025-01-01T00:00:00"
    )

    assert result["truth_status"] == "confirmed"
    assert result["holds"] is True
    assert result["positive_assertions"][0]["id"] == assertion.id
    assert invalid["error"]


def test_query_rejects_unresolved_subjects_and_relations():
    kg = _kg([])
    with pytest.raises(ValueError, match="unknown query subject"):
        query_assertions(kg, subject="unknown", predicate="flight_ability")
    with pytest.raises(ValueError, match="unknown query predicate"):
        query_assertions(kg, subject="bee", predicate="unknown")

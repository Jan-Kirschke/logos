"""Materialized and rendered views preserve multi-types and assertions."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import kuzu

from lnn.walks import WalkConfig, walk_for_entity
from m3.build_asp import materialize_asp
from m3.build_kuzu import materialize_kuzu
from m3.embed import render_kg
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
    EvidenceReference,
    IntervalValidity,
    KnowledgeGraph,
    Property,
    Source,
    SourceVersion,
)


def _typed_kg() -> KnowledgeGraph:
    source = Source(
        id="paper_source",
        type="academic_paper",
        title="Bee feeding behavior",
        publish_date="2024-01-01",
        retrieved_date="2025-01-01",
        version="v1",
    )
    source_version = SourceVersion(source=source)
    evidence = EvidenceReference(
        origin="publication",
        source_version_id=source_version.id,
        work_id="doi:10.1234/bees",
        passage="A bee eats a mouse.",
    )
    assertion = Assertion(
        subject="bee",
        predicate="eats",
        object=EntityValue(entity_id="mouse"),
        conditions=[
            AssertionCondition(key="flight_ability", value=BooleanValue(value=True))
        ],
        validity=IntervalValidity(
            valid_from=DateBoundary(
                state="date", value=DatePoint(value="2020", precision="year")
            ),
            valid_to=DateBoundary(state="open"),
        ),
        evidence_ids=[evidence.id],
        premise_ids=[],
    )
    kg = KnowledgeGraph(
        concepts={
            "animal": Concept(id="animal", label="Animal"),
            "insect": Concept(id="insect", label="Insect", subClassOf=["animal"]),
            "pollinator": Concept(id="pollinator", label="Pollinator"),
        },
        properties={
            "flight_ability": Property(
                id="flight_ability", label="flight ability", subject_types=["animal"]
            ),
            "eats": Property(
                id="eats",
                label="eats",
                subject_types=["pollinator"],
                object_type="entity",
                object_types=["animal"],
                cardinality="many",
            ),
        },
        entities={
            "bee": Entity(
                id="bee",
                labels=["Honey bee"],
                instanceOf="insect",
                types=["insect", "pollinator"],
            ),
            "mouse": Entity(id="mouse", labels=["Mouse"], instanceOf="animal"),
        },
        sources={"paper_source": source},
        source_versions=[source_version],
        evidence=[evidence],
        assertions=[assertion],
        revisions=[
            AssertionRevision(
                assertion_id=assertion.id,
                recorded_at=datetime(2025, 1, 2, tzinfo=UTC),
                decision="accepted",
                reason="Evidence verified.",
                evidence_ids=[evidence.id],
            )
        ],
    )
    assert kg.validate_references() == []
    return kg


def test_asp_and_embedding_rendering_use_all_types_and_canonical_assertions():
    kg = _typed_kg()

    asp = materialize_asp(kg)
    entity_text = next(node.text for node in render_kg(kg) if node.node_id == "bee")

    assert "insect(bee)." in asp
    assert "pollinator(bee)." in asp
    assert "a insect" in entity_text
    assert "a pollinator" in entity_text
    assert "eats: Mouse" in entity_text
    assert "when flight_ability" in entity_text
    assert "valid from 2020 to open" in entity_text


def test_kuzu_and_walks_keep_multi_types_and_assertion_context(tmp_path):
    kg = _typed_kg()
    db_path = tmp_path / "kg.kuzu"
    db = materialize_kuzu(kg, db_path)
    conn = kuzu.Connection(db)

    type_rows = conn.execute(
        """
        MATCH (:Entity {id: 'bee'})-[:InstanceOf]->(c:Concept)
        RETURN c.id ORDER BY c.id
        """
    )
    assert [type_rows.get_next()[0] for _ in range(type_rows.get_num_tuples())] == [
        "insect", "pollinator"
    ]

    row = conn.execute(
        "MATCH (a:Assertion {subject_id: 'bee'}) "
        "RETURN a.object_json, a.conditions, a.validity, a.evidence_ids"
    ).get_next()
    assert json.loads(row[0])["entity_id"] == "mouse"
    assert json.loads(row[1])[0]["key"] == "flight_ability"
    assert json.loads(row[2])["kind"] == "interval"
    assert row[3] == [kg.evidence[0].id]
    evidence_row = conn.execute("MATCH (e:Evidence) RETURN e.record").get_next()
    assert json.loads(evidence_row[0])["passage"] == "A bee eats a mouse."
    version_row = conn.execute(
        "MATCH (v:SourceVersion) RETURN v.snapshot"
    ).get_next()
    assert json.loads(version_row[0])["title"] == "Bee feeding behavior"
    revision_row = conn.execute(
        "MATCH (r:AssertionRevision) RETURN r.decision, r.evidence_ids"
    ).get_next()
    assert revision_row[0] == "accepted"
    assert revision_row[1] == kg.assertions[0].evidence_ids

    walk = walk_for_entity(
        conn,
        "bee",
        WalkConfig(
            taxonomy_depth=0,
            include_siblings=False,
            include_properties=True,
            include_rules=False,
        ),
    )
    assert walk == ["bee", "insect", "pollinator", "eats", "flight_ability", "mouse"]

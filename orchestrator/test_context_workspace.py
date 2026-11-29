import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from m3.query import StructuredQuery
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
    Property,
    TimelessValidity,
)
from orchestrator import context_workspace
from orchestrator.context_workspace import (
    ContextEvidence,
    ContextGap,
    ContextScope,
    ContextWorkspace,
    PremiseEntry,
    WorkspaceStore,
    build_context_workspace,
    context_report,
    main,
    stable_id,
)


def _workspace(**updates):
    values = {
        "id": stable_id("context", {"question": "Q", "kg": "v1"}),
        "question": "Q",
        "kg_version": "v1",
        "premises": [PremiseEntry(id="p1", statement="P", kind="accepted_assertion")],
    }
    values.update(updates)
    return ContextWorkspace(**values)


def test_context_ids_are_stable_and_references_are_validated():
    assert stable_id("premise", {"b": 2, "a": 1}) == stable_id("premise", {"a": 1, "b": 2})
    with pytest.raises(ValidationError, match="missing evidence"):
        _workspace(premises=[PremiseEntry(
            id="p1", statement="P", kind="candidate", evidence_ids=["missing"]
        )])
    with pytest.raises(ValidationError, match="missing premise"):
        _workspace(gaps=[ContextGap(id="g1", description="Gap", premise_id="missing", reason="unknown")])


def test_context_status_transitions_enforce_complete_answer():
    with pytest.raises(ValidationError, match="only a complete workspace"):
        _workspace(status="answered")
    workspace = _workspace(analysis_status="complete")
    assert workspace.transition("answered").status == "answered"
    with pytest.raises(ValueError, match="invalid workspace status transition"):
        workspace.transition("open")


def test_snapshot_save_is_content_addressed_idempotent_and_preview_is_read_only(tmp_path):
    store = WorkspaceStore(tmp_path / "contexts")
    workspace = _workspace()
    preview = store.save(workspace, dry_run=True)
    assert preview.created is False
    assert not (tmp_path / "contexts").exists()

    first = store.save(workspace)
    replay = store.save(workspace)
    assert first.created is True
    assert replay.created is False
    assert first.fingerprint == replay.fingerprint
    assert json.loads(Path(first.path).read_text()) == workspace.model_dump(mode="json")


def test_temporary_evidence_never_becomes_a_global_assertion():
    workspace = _workspace(evidence=[
        ContextEvidence(id="global", kind="accepted_assertion", assertion_id="assertion_a"),
        ContextEvidence(id="candidate", kind="candidate", truth_status="unknown"),
        ContextEvidence(id="derived", kind="derived"),
        ContextEvidence(
            id="against", kind="counterevidence", assertion_id="assertion_b", truth_status="conflicted"
        ),
        ContextEvidence(id="observed", kind="observation"),
    ])
    assert workspace.global_assertion_ids == ["assertion_a", "assertion_b"]
    with pytest.raises(ValidationError, match="temporary evidence"):
        ContextEvidence(id="temporary", kind="candidate", assertion_id="unreviewed")


def test_workspace_report_contains_references_without_private_document_text(tmp_path):
    workspace = _workspace(evidence=[
        ContextEvidence(
            id="source_evidence", kind="accepted_assertion", assertion_id="assertion_x",
            source_ids=["source_version_x"],
        ),
        ContextEvidence(
            id="counter", kind="counterevidence", assertion_id="assertion_y",
            source_ids=["source_version_y"], truth_status="refuted",
        ),
    ], gaps=[ContextGap(id="gap", description="Need another source", reason="unknown")])
    store = WorkspaceStore(tmp_path)
    saved = store.save(workspace)
    loaded = store.load(workspace.id, saved.fingerprint)
    report = context_report(loaded, fingerprint=saved.fingerprint)
    serialized = json.dumps(report)

    assert report["sources"] == ["source_version_x", "source_version_y"]
    assert report["counterevidence"][0]["assertion_id"] == "assertion_y"
    assert report["open_gaps"][0]["id"] == "gap"
    assert "private document passage" not in serialized
    assert "api_key" not in serialized.lower()
    assert "passage" not in serialized.lower()


def test_workspace_report_cli_emits_json(tmp_path, monkeypatch, capsys):
    workspace = _workspace()
    saved = WorkspaceStore(tmp_path).save(workspace)
    monkeypatch.setattr(context_workspace, "default_workspace_dir", lambda: tmp_path)
    monkeypatch.setattr(
        sys, "argv", ["context_workspace", "report", workspace.id, saved.fingerprint]
    )

    main()

    result = json.loads(capsys.readouterr().out)
    assert result["context_id"] == workspace.id
    assert result["fingerprint"] == saved.fingerprint


def test_biology_workspace_fixtures_have_expected_statuses():
    fixture_file = Path(__file__).resolve().parent.parent / "benchmarks/context/biology/workspace_cases.json"
    fixtures = json.loads(fixture_file.read_text(encoding="utf-8"))["cases"]
    for case in fixtures:
        entities = {
            "honeybee": Entity(id="honeybee", instanceOf="bee"),
            "region_a": Entity(id="region_a", instanceOf="place"),
            "region_b": Entity(id="region_b", instanceOf="place"),
        }
        assertions = []
        for record in case["assertions"]:
            conditions = (
                [AssertionCondition(
                    key="located_in", value=EntityValue(entity_id=record["location"])
                )]
                if record.get("location") else []
            )
            validity = None
            if "valid_from" in record:
                validity = IntervalValidity(
                    valid_from=DateBoundary(
                        state="date", value=DatePoint(value=record["valid_from"], precision="day")
                    ),
                    valid_to=DateBoundary(
                        state="date", value=DatePoint(value=record["valid_to"], precision="day")
                    ),
                )
            assertion_data = {
                "subject": record["subject"],
                "predicate": record["predicate"],
                "object": BooleanValue(value=True),
                "polarity": record["polarity"],
                "conditions": conditions,
            }
            if validity is not None:
                assertion_data["validity"] = validity
            assertions.append(Assertion(**assertion_data))
        kg = KnowledgeGraph(
            concepts={
                "bee": Concept(id="bee", label="Biene"),
                "place": Concept(id="place", label="Ort"),
            },
            entities=entities,
            properties={
                "can_fly": Property(id="can_fly", label="fliegen"),
                "has_wings": Property(id="has_wings", label="Flügel haben"),
                "located_in": Property(
                    id="located_in", label="befindet sich in", object_type="entity",
                    object_types=["place"],
                ),
            },
            assertions=assertions,
        )
        queries = [StructuredQuery(**query) for query in case["queries"]]
        workspace = build_context_workspace(
            kg,
            case["question"],
            queries,
            scope=ContextScope(**case["scope"]),
        )

        assert workspace.analysis_status == case["expected_analysis_status"], case["name"]
        assert [item.status for item in workspace.premises[:len(queries)]] == (
            case["expected_premise_statuses"]
        ), case["name"]
        assert len(workspace.gaps) == case["expected_gap_count"], case["name"]


def test_workspace_store_detects_snapshot_tampering(tmp_path):
    store = WorkspaceStore(tmp_path)
    workspace = _workspace()
    snapshot = store.save(workspace)
    Path(snapshot.path).write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="fingerprint mismatch"):
        store.load(workspace.id, snapshot.fingerprint)


def test_workspace_report_rejects_invalid_snapshot_fingerprints(tmp_path):
    with pytest.raises(ValueError, match="SHA-256"):
        WorkspaceStore(tmp_path).load("context", "../../secrets")


def test_builder_uses_stable_bounded_results_and_query_scope():
    assertion = Assertion(
        subject="bee", predicate="can_fly", object=BooleanValue(value=True)
    )
    kg = KnowledgeGraph(
        entities={"bee": Entity(id="bee", instanceOf="animal")},
        properties={"can_fly": Property(id="can_fly", label="can fly")},
        assertions=[assertion],
    )
    query = StructuredQuery(subject="bee", predicate="can_fly")
    first = build_context_workspace(kg, "Can bee fly?", [query], max_assertions=1)
    second = build_context_workspace(kg, "Can bee fly?", [query], max_assertions=1)

    assert first.id == second.id
    assert first.kg_version == second.kg_version
    assert first.entity_ids == ["bee"]
    assert first.premises[0].status == "confirmed"
    assert first.premises[0].evidence_ids == [first.evidence[0].id]
    assert first.global_assertion_ids == [assertion.id]


def test_builder_filters_neighborhood_by_grounded_location_and_conditions():
    place_a = Entity(id="place_a", instanceOf="place")
    place_b = Entity(id="place_b", instanceOf="place")
    location_a = AssertionCondition(
        key="located_in", value=EntityValue(entity_id="place_a")
    )
    location_b = AssertionCondition(
        key="located_in", value=EntityValue(entity_id="place_b")
    )
    kg = KnowledgeGraph(
        concepts={"place": Concept(id="place", label="place")},
        entities={
            "bee": Entity(id="bee", instanceOf="animal"),
            "place_a": place_a,
            "place_b": place_b,
        },
        properties={
            "can_fly": Property(id="can_fly", label="can fly"),
            "has_wings": Property(id="has_wings", label="has wings"),
            "located_in": Property(
                id="located_in", label="located in", object_type="entity", object_types=["place"]
            ),
        },
        assertions=[
            Assertion(subject="bee", predicate="can_fly", object=BooleanValue(value=True), conditions=[location_a]),
            Assertion(subject="bee", predicate="can_fly", object=BooleanValue(value=True), conditions=[location_b]),
            Assertion(subject="bee", predicate="has_wings", object=BooleanValue(value=True), conditions=[location_a]),
            Assertion(subject="bee", predicate="has_wings", object=BooleanValue(value=True), conditions=[location_b]),
        ],
    )
    workspace = build_context_workspace(
        kg,
        "Can bee fly in place_a?",
        [StructuredQuery(subject="bee", predicate="can_fly")],
        scope=ContextScope(location="place_a"),
    )

    assert {item.assertion_id for item in workspace.evidence} == {
        item.id for item in kg.assertions if location_a in item.conditions
    }
    assert any(item.statement == "bee has_wings" for item in workspace.premises)
    assert all(location_b not in item.conditions for item in workspace.evidence)


def test_multi_premise_analysis_preserves_unknown_and_ungrounded_gaps():
    kg = KnowledgeGraph(
        entities={"bee": Entity(id="bee", instanceOf="animal")},
        properties={
            "can_fly": Property(id="can_fly", label="can fly"),
            "has_wings": Property(id="has_wings", label="has wings"),
        },
        assertions=[Assertion(
            subject="bee", predicate="can_fly", object=BooleanValue(value=True)
        )],
    )
    workspace = build_context_workspace(
        kg,
        "Does bee fly and have wings?",
        [
            StructuredQuery(subject="bee", predicate="can_fly"),
            StructuredQuery(subject="bee", predicate="has_wings"),
        ],
        ungrounded_premises=["unresolved species identity"],
    )

    assert [premise.status for premise in workspace.premises] == [
        "confirmed", "unknown", "ungrounded"
    ]
    assert workspace.analysis_status == "blocked"
    assert {gap.reason for gap in workspace.gaps} == {"missing_evidence", "ungrounded"}
    assert not any(evidence.kind == "counterevidence" for evidence in workspace.evidence)


def test_opposing_assertions_remain_explicitly_conflicted():
    kg = KnowledgeGraph(
        entities={"bee": Entity(id="bee", instanceOf="animal")},
        properties={"can_fly": Property(id="can_fly", label="can fly")},
        assertions=[
            Assertion(subject="bee", predicate="can_fly", object=BooleanValue(value=True)),
            Assertion(
                subject="bee", predicate="can_fly", object=BooleanValue(value=True),
                polarity="negative",
            ),
        ],
    )
    workspace = build_context_workspace(
        kg, "Can bee fly?", [StructuredQuery(subject="bee", predicate="can_fly")]
    )

    assert workspace.analysis_status == "conflicted"
    assert workspace.premises[0].status == "conflicted"
    assert {item.kind for item in workspace.evidence} == {
        "accepted_assertion", "counterevidence"
    }
    assert len(workspace.global_assertion_ids) == 2

    limited = build_context_workspace(
        kg, "Can bee fly?", [StructuredQuery(subject="bee", predicate="can_fly")],
        max_assertions=1,
    )
    assert limited.analysis_status == "conflicted"
    assert limited.gaps[0].reason == "missing_evidence"


def test_builder_keeps_historical_knowledge_scopes_separate():
    accepted_at = datetime(2025, 1, 1, tzinfo=UTC)
    corrected_at = datetime(2026, 1, 1, tzinfo=UTC)
    original = Assertion(
        subject="bee", predicate="can_fly", object=BooleanValue(value=True),
        validity=TimelessValidity(),
    )
    correction = Assertion(
        subject="bee", predicate="can_fly", object=BooleanValue(value=True),
        polarity="negative", validity=TimelessValidity(),
    )
    kg = KnowledgeGraph(
        entities={"bee": Entity(id="bee", instanceOf="animal")},
        properties={"can_fly": Property(id="can_fly", label="can fly")},
        assertions=[original, correction],
        revisions=[
            AssertionRevision(
                assertion_id=original.id, recorded_at=accepted_at, decision="accepted",
                reason="Initial review.",
            ),
            AssertionRevision(
                assertion_id=correction.id, recorded_at=corrected_at, decision="accepted",
                reason="Correction.", supersedes=[original.id],
            ),
        ],
    )
    historical = build_context_workspace(
        kg, "Can bee fly?", [StructuredQuery(
            subject="bee", predicate="can_fly", known_at=accepted_at
        )]
    )
    current = build_context_workspace(
        kg, "Can bee fly?", [StructuredQuery(
            subject="bee", predicate="can_fly", known_at=corrected_at
        )]
    )

    assert historical.premises[0].status == "confirmed"
    assert historical.evidence[0].known_at == accepted_at
    assert current.premises[0].status == "refuted"
    assert current.evidence[0].known_at == corrected_at
    with pytest.raises(ValueError, match="same known_at"):
        build_context_workspace(kg, "mixed times", [
            StructuredQuery(subject="bee", predicate="can_fly", known_at=accepted_at),
            StructuredQuery(subject="bee", predicate="can_fly", known_at=corrected_at),
        ])


def test_builder_excludes_assertions_outside_valid_time():
    assertion = Assertion(
        subject="bee",
        predicate="can_fly",
        object=BooleanValue(value=True),
        validity=IntervalValidity(
            valid_from=DateBoundary(
                state="date", value=DatePoint(value="2020-01-01", precision="day")
            ),
            valid_to=DateBoundary(
                state="date", value=DatePoint(value="2021-01-01", precision="day")
            ),
        ),
    )
    kg = KnowledgeGraph(
        entities={"bee": Entity(id="bee", instanceOf="animal")},
        properties={"can_fly": Property(id="can_fly", label="can fly")},
        assertions=[assertion],
    )
    matching = build_context_workspace(
        kg,
        "Can bee fly in 2020?",
        [StructuredQuery(subject="bee", predicate="can_fly")],
        scope=ContextScope(valid_at=DatePoint(value="2020-06-01", precision="day")),
    )
    outside = build_context_workspace(
        kg,
        "Can bee fly in 2022?",
        [StructuredQuery(subject="bee", predicate="can_fly")],
        scope=ContextScope(valid_at=DatePoint(value="2022-06-01", precision="day")),
    )

    assert matching.premises[0].status == "confirmed"
    assert outside.premises[0].status == "unknown"
    assert outside.evidence == []
    assert outside.gaps[0].reason == "missing_evidence"


def test_evidence_must_reference_known_premise():
    with pytest.raises(ValidationError, match="missing premise"):
        _workspace(evidence=[ContextEvidence(
            id="e1", kind="observation", premise_id="missing"
        )])

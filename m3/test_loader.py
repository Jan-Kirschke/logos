"""Loader tests for legacy entities, normalized types and assertion files."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

from m3.loader import load_kg
from m3.schema import Assertion, BooleanValue, EvidenceReference, source_version_id


def _project(root: Path) -> Path:
    ontology = root / "ontology"
    ontology.mkdir(parents=True)
    (ontology / "concepts.yaml").write_text(
        yaml.safe_dump([
            {"id": "animal", "label": "Animal"},
            {"id": "insect", "label": "Insect", "subClassOf": ["animal"]},
            {"id": "pollinator", "label": "Pollinator"},
        ]),
        encoding="utf-8",
    )
    (ontology / "properties.yaml").write_text(
        yaml.safe_dump([
            {"id": "flight_ability", "label": "flight ability"},
            {
                "id": "eats",
                "label": "eats",
                "subject_types": ["pollinator"],
                "object_type": "entity",
                "object_types": ["animal"],
            },
        ]),
        encoding="utf-8",
    )
    (root / "facts").mkdir()
    (root / "facts/legacy.yaml").write_text(
        yaml.safe_dump([{"id": "legacy_bee", "instanceOf": "insect"}]),
        encoding="utf-8",
    )
    return root


def test_loader_normalizes_legacy_and_multi_type_entities_and_assertion_bundles(tmp_path):
    root = _project(tmp_path)
    bundle = root / "datasets/biology"
    bundle.mkdir(parents=True)
    (bundle / "entities.yaml").write_text(
        yaml.safe_dump([{
            "id": "bee",
            "labels": ["Honey bee"],
            "instanceOf": ["insect", "pollinator"],
        }]),
        encoding="utf-8",
    )
    assertion = {
        "subject": "bee",
        "predicate": "eats",
        "object": {"kind": "entity", "entity_id": "legacy_bee"},
        "polarity": "positive",
    }
    (bundle / "assertions.yaml").write_text(yaml.safe_dump([assertion]), encoding="utf-8")
    (root / "assertions").mkdir()
    (root / "assertions/legacy.yaml").write_text(
        yaml.safe_dump([{
            "subject": "legacy_bee",
            "predicate": "flight_ability",
            "object": {"kind": "boolean", "value": True},
        }]),
        encoding="utf-8",
    )

    kg = load_kg(root)

    assert kg.entities["legacy_bee"].id == "legacy_bee"
    assert kg.entities["legacy_bee"].all_types == ["insect"]
    assert kg.entities["bee"].instanceOf == "insect"
    assert kg.entities["bee"].all_types == ["insect", "pollinator"]
    assert {assertion.subject for assertion in kg.assertions} == {"bee", "legacy_bee"}
    assert all(assertion.id.startswith("assertion_") for assertion in kg.assertions)
    assert kg.validate_references() == []


def test_loader_rejects_duplicate_type_references_without_renaming_entity(tmp_path):
    root = _project(tmp_path)
    facts = root / "facts/legacy.yaml"
    facts.write_text(
        yaml.safe_dump([{"id": "legacy_bee", "instanceOf": ["insect", "insect"]}]),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="legacy_bee.*duplicate type references"):
        load_kg(root)

    saved = yaml.safe_load(facts.read_text(encoding="utf-8"))
    assert saved[0]["id"] == "legacy_bee"


def test_loader_rejects_unknown_type_and_assertion_relations(tmp_path):
    root = _project(tmp_path)
    facts = root / "facts/legacy.yaml"
    facts.write_text(
        yaml.safe_dump([{"id": "legacy_bee", "instanceOf": ["missing_type"]}]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="legacy_bee.*missing_type"):
        load_kg(root)

    facts.write_text(
        yaml.safe_dump([{"id": "legacy_bee", "instanceOf": "insect"}]),
        encoding="utf-8",
    )
    (root / "assertions").mkdir()
    (root / "assertions/broken.yaml").write_text(
        yaml.safe_dump([{
            "subject": "legacy_bee",
            "predicate": "missing_relation",
            "object": {"kind": "boolean", "value": True},
        }]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unknown relation 'missing_relation'"):
        load_kg(root)


def test_loader_round_trips_assertion_revisions_and_valid_time(tmp_path):
    root = _project(tmp_path)
    (root / "assertions").mkdir()
    assertion = Assertion(
        subject="legacy_bee",
        predicate="flight_ability",
        object=BooleanValue(value=True),
        validity={
            "kind": "interval",
            "valid_from": {
                "state": "date",
                "value": {"value": "2020", "precision": "year"},
            },
            "valid_to": {"state": "open"},
        },
    )
    (root / "assertions/claims.yaml").write_text(
        yaml.safe_dump([assertion.model_dump(mode="json", exclude={"id"})]),
        encoding="utf-8",
    )
    (root / "revisions").mkdir()
    revision = {
        "assertion_id": assertion.id,
        "recorded_at": "2026-01-01T00:00:00Z",
        "decision": "accepted",
        "reason": "Beleg erstmals geprüft und aufgenommen.",
    }
    (root / "revisions/reviews.yaml").write_text(
        yaml.safe_dump([revision]), encoding="utf-8"
    )

    kg = load_kg(root)

    assert kg.assertions[0].id == assertion.id
    assert kg.assertions[0].validity.model_dump(mode="json")["valid_from"]["value"] == {
        "value": "2020", "precision": "year"
    }
    assert kg.revisions[0].id.startswith("revision_")
    assert kg.assertions_as_known_at(datetime(2025, 12, 31, tzinfo=UTC)) == []
    assert kg.assertions_as_known_at(datetime(2026, 1, 1, tzinfo=UTC)) == [kg.assertions[0]]
    assert kg.validate_references() == []


def test_loader_keeps_old_source_versions_and_resolves_evidence(tmp_path):
    root = _project(tmp_path)
    (root / "ontology/sources.yaml").write_text(
        yaml.safe_dump([{
            "id": "paper_source",
            "type": "academic_paper",
            "title": "Corrected title",
            "publish_date": "2024-01-01",
            "retrieved_date": "2026-01-01",
            "version": "v2",
        }]),
        encoding="utf-8",
    )
    (root / "source_versions").mkdir()
    (root / "source_versions/old.yaml").write_text(
        yaml.safe_dump([{
            "source": {
                "id": "paper_source",
                "type": "academic_paper",
                "title": "Original title",
                "publish_date": "2024-01-01",
                "retrieved_date": "2025-01-01",
                "version": "v1",
            }
        }]),
        encoding="utf-8",
    )
    (root / "assertions").mkdir()
    evidence = EvidenceReference(
        origin="publication",
        source_version_id=source_version_id("paper_source", "v1"),
        work_id="doi:10.1234/abc",
        passage="A bee flies.",
        start_offset=0,
        end_offset=12,
    )
    assertion = {
        "subject": "legacy_bee",
        "predicate": "flight_ability",
        "object": {"kind": "boolean", "value": True},
        "evidence_ids": [evidence.id],
    }
    (root / "assertions/claims.yaml").write_text(
        yaml.safe_dump([assertion]), encoding="utf-8"
    )
    (root / "evidence").mkdir()
    (root / "evidence/paper.yaml").write_text(
        yaml.safe_dump([evidence.model_dump(mode="json")]), encoding="utf-8"
    )

    kg = load_kg(root)
    versions = {version.source.version: version for version in kg.source_versions}

    assert versions["v1"].source.title == "Original title"
    assert versions["v2"].source.title == "Corrected title"
    assert kg.assertions[0].evidence_ids == [kg.evidence[0].id]
    assert kg.evidence[0].source_version_id == versions["v1"].id
    assert kg.validate_references() == []


def test_loader_rejects_unknown_revision_assertion_reference(tmp_path):
    root = _project(tmp_path)
    (root / "revisions").mkdir()
    (root / "revisions/orphan.yaml").write_text(
        yaml.safe_dump([{
            "assertion_id": "assertion_123456789012345678901234",
            "recorded_at": "2026-01-01T00:00:00Z",
            "decision": "accepted",
            "reason": "Orphaned reference.",
        }]),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Revision references unknown assertion"):
        load_kg(root)


def test_loader_rejects_duplicate_assertions_across_source_files(tmp_path):
    root = _project(tmp_path)
    assertion = {
        "subject": "legacy_bee",
        "predicate": "flight_ability",
        "object": {"kind": "boolean", "value": True},
    }
    (root / "assertions").mkdir()
    for filename in ("first.yaml", "second.yaml"):
        (root / "assertions" / filename).write_text(
            yaml.safe_dump([assertion]), encoding="utf-8"
        )

    with pytest.raises(ValueError, match="Duplicate assertion id"):
        load_kg(root)

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from m3.loader import load_kg
from m3.migration import apply_migration, preview_migration


def _legacy_project(root: Path) -> None:
    from m3.test_build import _project

    _project(root)
    (root / "ontology" / "sources.yaml").write_text(
        yaml.safe_dump(
            [
                {
                    "id": "source_paper",
                    "type": "academic_paper",
                    "title": "Legacy paper",
                    "authors": ["Researcher"],
                    "publish_date": "2020-01-01",
                    "retrieved_date": "2024-01-01",
                    "version": "1.0.0",
                    "metrics": {"peer_reviewed": True},
                }
            ]
        ),
        encoding="utf-8",
    )
    (root / "datasets/biology/entities.yaml").write_text(
        yaml.safe_dump(
            [
                {
                    "id": "bee",
                    "labels": ["Bee"],
                    "instanceOf": "animal",
                    "hasProperty": [
                        {"property": "flies", "source_ref": "source_paper"}
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )


def test_migration_preview_is_read_only_and_apply_is_confirmed(tmp_path):
    _legacy_project(tmp_path)
    entity_file = tmp_path / "datasets/biology/entities.yaml"
    before = entity_file.read_bytes()

    preview = preview_migration(tmp_path)

    assert preview.has_changes
    assert preview.counts["legacy_assertions"] == 1
    assert entity_file.read_bytes() == before
    with pytest.raises(ValueError, match="confirm=True"):
        apply_migration(tmp_path)

    result = apply_migration(tmp_path, confirm=True)
    kg = load_kg(tmp_path)

    assert result.applied
    assert result.backup_path is not None
    assert not yaml.safe_load(entity_file.read_text(encoding="utf-8"))[0].get("hasProperty")
    assert len(kg.assertions) == 1
    assert len(kg.evidence) == 1
    assert len(kg.revisions) == 1
    assert (tmp_path / "migration/last-report.json").is_file()

    second = preview_migration(tmp_path)
    assert not second.has_changes
    assert apply_migration(tmp_path, confirm=True).applied is False


def test_repo_migrated_entities_serve_query_and_ask_with_context_and_second_run_is_noop(
    tmp_path, monkeypatch
):
    from m3 import tools
    from orchestrator import pipeline

    root = Path(__file__).resolve().parent.parent
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(
        "orchestrator.context_workspace.default_workspace_dir", lambda: tmp_path
    )
    pipeline._default_orchestrator.cache_clear()
    tools._kg.cache_clear()

    preview = preview_migration(root)
    assert not preview.has_changes
    assert apply_migration(root, confirm=True).applied is False

    for entity_id, predicate_id, question in (
        ("pingu", "swims", "Does pingu swims?"),
        ("iron", "biologically_essential", "Does iron biologically_essential?"),
        ("model_s", "electric_powertrain", "Does model_s electric_powertrain?"),
    ):
        symbolic = tools.query(f"has_{predicate_id}", entity_id)
        assert symbolic["truth_status"] == "confirmed"
        assert symbolic["holds"] is True

        contextual = tools.ask_with_context(question)
        assert contextual["ok"] is True
        assert contextual["truth_status"] == "confirmed"
        assert contextual["holds"] is True

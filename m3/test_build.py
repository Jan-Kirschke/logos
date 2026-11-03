from __future__ import annotations

import importlib
from pathlib import Path

import pytest
import yaml

build_module = importlib.import_module("m3.build")


def _project(root: Path) -> None:
    ontology = root / "ontology"
    ontology.mkdir(parents=True)
    (ontology / "concepts.yaml").write_text(
        yaml.safe_dump([{"id": "animal", "label": "Animal"}]),
        encoding="utf-8",
    )
    (ontology / "properties.yaml").write_text(
        yaml.safe_dump([{"id": "flies", "label": "Flies"}]),
        encoding="utf-8",
    )
    domain = root / "datasets" / "biology"
    domain.mkdir(parents=True)
    (domain / "entities.yaml").write_text(
        yaml.safe_dump(
            [{"id": "bee", "labels": ["Bee"], "instanceOf": "animal"}]
        ),
        encoding="utf-8",
    )
    (root / "assertions").mkdir()
    (root / "assertions" / "claims.yaml").write_text("[]\n", encoding="utf-8")


def _fake_kuzu(kg, path):
    path.mkdir(parents=True)
    (path / "marker").write_text(str(len(kg.entities)), encoding="utf-8")


def _fake_lance(kg, path):
    path.mkdir(parents=True)
    (path / "marker").write_text(str(len(kg.entities)), encoding="utf-8")


def test_stage_build_keeps_active_artifacts_untouched_and_records_one_fingerprint(
    tmp_path, monkeypatch
):
    _project(tmp_path)
    active = tmp_path / "build"
    active.mkdir()
    (active / "program.lp").write_text("active", encoding="utf-8")
    monkeypatch.setattr(build_module, "materialize_kuzu", _fake_kuzu)
    monkeypatch.setattr(build_module, "materialize_lance", _fake_lance)

    artifacts = build_module.stage_build(tmp_path)

    assert (active / "program.lp").read_text(encoding="utf-8") == "active"
    assert artifacts.asp_path.is_file()
    assert artifacts.kuzu_path.is_dir()
    assert artifacts.lance_path is not None and artifacts.lance_path.is_dir()
    manifest = yaml.safe_load(artifacts.manifest_path.read_text(encoding="utf-8"))
    assert manifest["fingerprint"] == artifacts.fingerprint


def test_existing_assertion_changes_the_staged_version(tmp_path, monkeypatch):
    _project(tmp_path)
    monkeypatch.setattr(build_module, "materialize_kuzu", _fake_kuzu)
    monkeypatch.setattr(build_module, "materialize_lance", _fake_lance)

    first = build_module.stage_build(tmp_path, skip_vectors=True)
    (tmp_path / "assertions" / "claims.yaml").write_text(
        yaml.safe_dump(
            [
                {
                    "subject": "bee",
                    "predicate": "flies",
                    "object": {"kind": "boolean", "value": True},
                    "polarity": "negative",
                }
            ]
        ),
        encoding="utf-8",
    )
    second = build_module.stage_build(tmp_path, skip_vectors=True)

    assert first.fingerprint != second.fingerprint
    assert first.staging_root != second.staging_root


def test_build_failure_does_not_modify_active_build(tmp_path, monkeypatch):
    _project(tmp_path)
    active = tmp_path / "build"
    active.mkdir()
    (active / "program.lp").write_text("active", encoding="utf-8")

    def fail(*args, **kwargs):
        raise RuntimeError("index build failed")

    monkeypatch.setattr(build_module, "materialize_kuzu", fail)

    with pytest.raises(RuntimeError, match="index build failed"):
        build_module.build(tmp_path, skip_vectors=True)

    assert (active / "program.lp").read_text(encoding="utf-8") == "active"

from __future__ import annotations

import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from m3.wikidata import import_seed, normalize_seed_fixture, verify_seed_fixture

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "datasets" / "biology" / "wikidata-seed"


def test_biology_seed_fixture_has_frozen_provenance_and_kind_separation():
    verification = verify_seed_fixture(SEED, project_root=ROOT)

    assert verification.dataset_id == "biology-wikidata-seed"
    assert verification.snapshot_sha256
    assert verification.qids == ["Q30034", "Q5113", "Q93208"]
    assert verification.class_qids == ["Q5113"]
    assert verification.individual_qids == ["Q30034", "Q93208"]
    assert verification.statement_count == 3


def test_seed_normalization_keeps_external_ids_aliases_and_multiple_type_targets():
    normalized = normalize_seed_fixture(SEED, project_root=ROOT)

    honeybee = next(item for item in normalized.items if item.local_id == "honeybee")
    bird = next(item for item in normalized.items if item.local_id == "bird")
    assert honeybee.external_ids == {"wikidata": "Q30034"}
    assert "Apis mellifera" in honeybee.aliases
    assert honeybee.type_ids == ["animal"]
    assert bird.parent_type_ids == ["animal"]
    assert not normalized.deferred


def test_seed_import_defaults_to_preview_and_replays_idempotently(tmp_path):
    import shutil

    from m3.build import _SOURCE_DIRS

    for directory in _SOURCE_DIRS:
        source = ROOT / directory
        if source.exists():
            shutil.copytree(source, tmp_path / directory)

    preview = import_seed(SEED, tmp_path)
    assert preview.applied is False
    assert preview.changes
    assert not (tmp_path / "datasets/biology/sources.yaml").read_text(encoding="utf-8").endswith(
        "wikidata-seed\n"
    )

    captured = {}

    def stage_builder(project_root, *, source_root):
        captured["source_root"] = source_root
        return SimpleNamespace(fingerprint="seed-version", source_root=source_root)

    class FakePublisher:
        def __init__(self, project_root):
            self.project_root = project_root

        def publish(self, artifacts):
            for directory in _SOURCE_DIRS:
                source = artifacts.source_root / directory
                target = self.project_root / directory
                if target.exists():
                    shutil.rmtree(target)
                if source.exists():
                    shutil.copytree(source, target)
            return SimpleNamespace(fingerprint=artifacts.fingerprint)

    applied = import_seed(
        SEED,
        tmp_path,
        approve=True,
        stage_builder=stage_builder,
        publisher_factory=FakePublisher,
    )
    repeated = import_seed(
        SEED,
        tmp_path,
        approve=True,
        stage_builder=stage_builder,
        publisher_factory=FakePublisher,
    )

    assert applied.applied is True
    assert applied.published_version == "seed-version"
    assert repeated.applied is False
    assert "wikidata_seed_biology_wikidata_seed" in (
        tmp_path / "datasets/biology/sources.yaml"
    ).read_text(encoding="utf-8")


def test_seed_fixture_rejects_changed_snapshot_bytes(tmp_path):
    seed = tmp_path / "seed"
    shutil.copytree(SEED, seed)
    snapshot = seed / "snapshot.jsonl"
    snapshot.write_text(snapshot.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match="checksum mismatch"):
        verify_seed_fixture(seed)


def test_seed_normalization_defers_somevalue_and_unknown_qualifiers(tmp_path):
    seed = tmp_path / "seed"
    shutil.copytree(SEED, seed)
    lines = (seed / "snapshot.jsonl").read_text(encoding="utf-8").splitlines()
    item = json.loads(lines[0])
    statement = item["claims"]["P31"][0]
    statement["value"] = {"somevalue": True}
    statement["qualifiers"] = {"P999": [{"value": "unsupported"}]}
    lines[0] = json.dumps(item, separators=(",", ":"))
    snapshot = "\n".join(lines) + "\n"
    (seed / "snapshot.jsonl").write_text(snapshot, encoding="utf-8")
    import hashlib

    manifest_path = seed / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["snapshot_sha256"] = hashlib.sha256(
        (seed / "snapshot.jsonl").read_bytes()
    ).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    normalized = normalize_seed_fixture(seed)

    assert len(normalized.deferred) == 1
    assert "somevalue" in (normalized.deferred[0].deferred_reason or "")
    assert normalized.items[0].statements[0].references


def test_seed_fixture_rejects_item_outside_manifest_allowlist(tmp_path):
    seed = tmp_path / "seed"
    shutil.copytree(SEED, seed)
    lines = (seed / "snapshot.jsonl").read_text(encoding="utf-8").splitlines()
    item = json.loads(lines[0])
    item["id"] = "Q999999"
    (seed / "snapshot.jsonl").write_text(
        "\n".join([json.dumps(item), *lines[1:]]) + "\n", encoding="utf-8"
    )
    import hashlib

    manifest_path = seed / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["snapshot_sha256"] = hashlib.sha256(
        (seed / "snapshot.jsonl").read_bytes()
    ).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="allowlist"):
        verify_seed_fixture(seed)

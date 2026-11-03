from __future__ import annotations

import importlib
import json
import shutil
from pathlib import Path

import pytest

from m3.publisher import PublicationBusy, PublicationLock, Publisher

build_module = importlib.import_module("m3.build")


def _project(root: Path) -> None:
    from m3.test_build import _project as make_project

    make_project(root)


def _fake_kuzu(kg, path):
    path.mkdir(parents=True)
    (path / "marker").write_text(str(len(kg.entities)), encoding="utf-8")


def _fake_lance(kg, path):
    path.mkdir(parents=True)
    (path / "marker").write_text(str(len(kg.entities)), encoding="utf-8")


def _future_copy(source: Path, target: Path) -> None:
    from m3.build import _SOURCE_DIRS

    target.mkdir()
    for directory in _SOURCE_DIRS:
        source_path = source / directory
        if source_path.exists():
            shutil.copytree(source_path, target / directory)


def test_publisher_writes_journal_backups_and_commit_proof(tmp_path, monkeypatch):
    _project(tmp_path)
    monkeypatch.setattr(build_module, "materialize_kuzu", _fake_kuzu)
    monkeypatch.setattr(build_module, "materialize_lance", _fake_lance)
    staged = build_module.stage_build(tmp_path)

    result = Publisher(tmp_path).publish(staged)

    journal = json.loads(result.journal_path.read_text(encoding="utf-8"))
    state = json.loads((tmp_path / "build/.publication-state.json").read_text(encoding="utf-8"))
    assert journal["status"] == "committed"
    assert journal["fingerprint"] == staged.fingerprint
    assert state["status"] == "published"
    assert result.backup_root.is_dir()
    assert (tmp_path / "build/program.lp").is_file()
    assert (tmp_path / "build/kg.kuzu").is_dir()
    assert (tmp_path / "build/kg.lance").is_dir()


def test_publish_failure_during_install_rolls_back_sources_and_indexes(tmp_path, monkeypatch):
    _project(tmp_path)
    active_build = tmp_path / "build"
    active_build.mkdir()
    (active_build / "program.lp").write_text("old-program", encoding="utf-8")
    (active_build / "kg.kuzu").mkdir()
    (active_build / "kg.kuzu/marker").write_text("old-kuzu", encoding="utf-8")
    (active_build / "kg.lance").mkdir()
    (active_build / "kg.lance/marker").write_text("old-lance", encoding="utf-8")
    old_entities = (tmp_path / "datasets/biology/entities.yaml").read_bytes()
    monkeypatch.setattr(build_module, "materialize_kuzu", _fake_kuzu)
    monkeypatch.setattr(build_module, "materialize_lance", _fake_lance)
    staged = build_module.stage_build(tmp_path)

    def fail(phase: str) -> None:
        if phase == "sources_installed":
            raise RuntimeError("injected publication failure")

    with pytest.raises(RuntimeError, match="injected publication failure"):
        Publisher(tmp_path, phase_hook=fail).publish(staged)

    assert (tmp_path / "datasets/biology/entities.yaml").read_bytes() == old_entities
    assert (active_build / "program.lp").read_text(encoding="utf-8") == "old-program"
    assert (active_build / "kg.kuzu/marker").read_text(encoding="utf-8") == "old-kuzu"
    assert (active_build / "kg.lance/marker").read_text(encoding="utf-8") == "old-lance"
    journal = json.loads(
        (tmp_path / "build/.publication-journal.json").read_text(encoding="utf-8")
    )
    assert journal["status"] == "rolled_back"


def test_publisher_rejects_a_second_process_without_overwriting(tmp_path, monkeypatch):
    _project(tmp_path)
    monkeypatch.setattr(build_module, "materialize_kuzu", _fake_kuzu)
    monkeypatch.setattr(build_module, "materialize_lance", _fake_lance)
    staged = build_module.stage_build(tmp_path)
    lock = PublicationLock(tmp_path / "build/.publication.lock")
    lock.acquire()
    try:
        with pytest.raises(PublicationBusy):
            Publisher(tmp_path).publish(staged)
    finally:
        lock.release()


def test_recovery_resumes_candidate_statuses_without_recounting_completed_updates(
    tmp_path, monkeypatch
):
    _project(tmp_path)
    monkeypatch.setattr(build_module, "materialize_kuzu", _fake_kuzu)
    monkeypatch.setattr(build_module, "materialize_lance", _fake_lance)
    staged = build_module.stage_build(tmp_path)
    calls: list[str] = []
    fail_once = {"second": True}

    def update(candidate_id: str, status: str) -> None:
        calls.append(f"{candidate_id}:{status}")
        if candidate_id == "second" and fail_once["second"]:
            fail_once["second"] = False
            raise RuntimeError("candidate status update interrupted")

    with pytest.raises(RuntimeError, match="candidate status update interrupted"):
        Publisher(tmp_path).publish(
            staged,
            candidate_statuses={"first": "promoted", "second": "promoted"},
            status_updater=update,
        )

    recovered = __import__("m3.publisher", fromlist=["recover_publication"]).recover_publication(
        tmp_path,
        status_updater=update,
    )

    assert recovered.action == "candidate_statuses_recovered"
    assert calls == ["first:promoted", "second:promoted", "second:promoted"]
    journal = json.loads(
        (tmp_path / "build/.publication-journal.json").read_text(encoding="utf-8")
    )
    assert journal["status"] == "committed"
    assert journal["candidate_status_updates"] == {
        "first": "promoted",
        "second": "promoted",
    }


def test_recovery_rolls_back_an_interrupted_install_from_its_backup(tmp_path, monkeypatch):
    _project(tmp_path)
    monkeypatch.setattr(build_module, "materialize_kuzu", _fake_kuzu)
    monkeypatch.setattr(build_module, "materialize_lance", _fake_lance)
    active_build = tmp_path / "build"
    active_build.mkdir(exist_ok=True)
    (active_build / "program.lp").write_text("old", encoding="utf-8")
    backup_root = active_build / ".publication-backups" / "manual"
    publisher = Publisher(tmp_path)
    journal = {"backed_up_sources": [], "backed_up_artifacts": []}
    publisher._backup_active(backup_root, journal)
    (tmp_path / "datasets/biology/entities.yaml").write_text("broken", encoding="utf-8")
    (active_build / "program.lp").write_text("partial", encoding="utf-8")
    (active_build / ".publication-journal.json").write_text(
        json.dumps(
            {
                "transaction_id": "manual",
                "status": "installing",
                "phase": "sources_installed",
                "backup_root": str(backup_root),
                "fingerprint": build_module.source_fingerprint(tmp_path),
            }
        ),
        encoding="utf-8",
    )

    from m3.publisher import recover_publication

    result = recover_publication(tmp_path)

    assert result.action == "rolled_back"
    assert (active_build / "program.lp").read_text(encoding="utf-8") == "old"
    assert "broken" not in (tmp_path / "datasets/biology/entities.yaml").read_text(
        encoding="utf-8"
    )

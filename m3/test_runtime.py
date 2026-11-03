from __future__ import annotations

import json
from pathlib import Path

import pytest

from m3.build import source_fingerprint
from m3.runtime import RuntimeVersionConflict, published_version


def _project(root: Path) -> None:
    from m3.test_build import _project as make_project

    make_project(root)


def test_published_version_rejects_manual_yaml_changes(tmp_path):
    _project(tmp_path)
    build = tmp_path / "build"
    build.mkdir()
    fingerprint = source_fingerprint(tmp_path)
    (build / ".publication-state.json").write_text(
        json.dumps({"status": "published", "fingerprint": fingerprint}),
        encoding="utf-8",
    )

    assert published_version(tmp_path) == fingerprint
    (tmp_path / "datasets/biology/entities.yaml").write_text(
        "- id: manually_changed\n  instanceOf: animal\n",
        encoding="utf-8",
    )

    with pytest.raises(RuntimeVersionConflict):
        published_version(tmp_path)


def test_published_version_blocks_an_in_progress_state(tmp_path):
    _project(tmp_path)
    build = tmp_path / "build"
    build.mkdir()
    (build / ".publication-state.json").write_text(
        json.dumps({"status": "update_in_progress"}),
        encoding="utf-8",
    )

    from m3.runtime import RuntimeUnavailable

    with pytest.raises(RuntimeUnavailable):
        published_version(tmp_path)

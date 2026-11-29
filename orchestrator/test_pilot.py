from __future__ import annotations

from pathlib import Path

from orchestrator.pilot import run_offline_pilot


def test_offline_pilot_runs_seed_and_two_growth_passes_without_duplicate_promotions(tmp_path):
    report = run_offline_pilot(output_path=tmp_path / "pilot.json")
    repeated_report = run_offline_pilot(output_path=tmp_path / "pilot-repeat.json")

    assert report["status"] == "complete"
    assert report["seed"]["applied"] is True
    assert report["runs"]["first"]["promotions"] == 0
    assert report["runs"]["second"]["promotions"] == 1
    assert report["runs"]["repeated"]["promotions"] == 0
    assert report["duplicate_promotions"] == 0
    assert report["historical_revision"]["preserved"] is True
    assert report["invalid_controls"] >= 1
    assert report["publication_documents"] == repeated_report["publication_documents"]
    assert report["duplicate_promotions"] == repeated_report["duplicate_promotions"] == 0
    assert (tmp_path / "pilot.json").is_file()

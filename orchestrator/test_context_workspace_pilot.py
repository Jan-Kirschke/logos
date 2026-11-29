from orchestrator.context_workspace_pilot import run_context_pilot


def test_offline_workspace_pilot_replays_snapshots_without_kg_mutation(tmp_path):
    report = run_context_pilot(output_dir=tmp_path)

    assert report["status"] == "complete"
    assert report["context_id_stable"] is True
    assert report["first_fingerprint_stable"] is True
    assert report["second_fingerprint_stable"] is True
    assert report["new_evidence_reused"] is True
    assert report["new_evidence_is_temporary"] is True
    assert report["global_kg_mutations"] == 0

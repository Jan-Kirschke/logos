from __future__ import annotations

from orchestrator.live_dry_run import run_live_dry_run


def test_live_dry_run_is_mutations_free_and_opt_in(monkeypatch, tmp_path):
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    not_run = run_live_dry_run(
        tmp_path,
        topic="pilot publication",
        domain="biology",
    )
    pending = run_live_dry_run(
        tmp_path,
        topic="pilot publication",
        domain="biology",
        enable=True,
    )

    assert not_run.status == "not_run"
    assert pending.status == "pending_access"
    assert not (tmp_path / "candidates").exists()

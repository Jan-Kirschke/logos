from __future__ import annotations

from orchestrator import live_dry_run
from orchestrator.knowledge_growth import GrowthReport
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


def test_live_dry_run_reports_complete_and_blocked_without_mutation(monkeypatch, tmp_path):
    monkeypatch.setenv("SERPER_API_KEY", "test")
    monkeypatch.setenv("OPENAI_API_KEY", "test")

    class Service:
        def __init__(self, report):
            self.report = report

        def run(self, topics, config):
            assert config.dry_run is True
            assert config.max_promotions == 0
            return self.report

    monkeypatch.setattr(
        live_dry_run,
        "create_growth_service",
        lambda root: Service(
            GrowthReport(
                found_papers=1,
                documents=1,
                context_nodes=2,
                candidates=1,
                evidence_mappings=[{"document_id": "document-test", "passage_start": 0}],
            )
        ),
    )
    complete = run_live_dry_run(
        tmp_path, topic="pilot", domain="biology", enable=True
    )
    assert complete.status == "complete"
    assert complete.report["documents"] == 1

    monkeypatch.setattr(
        live_dry_run,
        "create_growth_service",
        lambda root: Service(
            GrowthReport(
                found_papers=1,
                documents=1,
                context_nodes=2,
                evidence_mappings=[{"document_id": "document-test", "passage_start": 0}],
                errors=["HTTP 403"],
            )
        ),
    )
    blocked = run_live_dry_run(
        tmp_path, topic="pilot", domain="biology", enable=True
    )
    assert blocked.status == "blocked"
    assert blocked.report["errors"] == ["HTTP 403"]
    assert not (tmp_path / "candidates").exists()

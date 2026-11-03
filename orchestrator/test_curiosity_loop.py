from __future__ import annotations

from pathlib import Path

from m3.test_build import _project
from orchestrator.curiosity_loop import select_research_targets
from orchestrator.knowledge_growth import CandidateRepository, KnowledgeCandidate, KnowledgeClaim


def test_curiosity_selection_is_finite_and_uses_attempt_history(tmp_path):
    _project(tmp_path)
    repository = CandidateRepository(tmp_path / "candidates")
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="bee", predicate="flies", value=True, domain="biology"
        )
    )
    repository.save(candidate)

    first = select_research_targets(tmp_path, limit=2)
    assert first[0]["entity"] == "bee"
    assert first[0]["reason"] == "open candidate"

    repository.record_research_attempt("bee\x1fflies", {"result": "failed"})
    second = select_research_targets(tmp_path, limit=2)
    assert all(
        not (item["entity"] == "bee" and item["predicate"] == "flies")
        for item in second
    )
    assert len(second) <= 2

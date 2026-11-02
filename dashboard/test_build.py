from __future__ import annotations

from types import SimpleNamespace

from dashboard import build
from dashboard.cases import Case
from m3.schema import Assertion, BooleanValue, KnowledgeGraph


def test_collect_traces_preserves_unknown_and_conflicted_states(monkeypatch):
    statuses = {"unknown case": "unknown", "conflict case": "conflicted"}

    class FakeOrchestrator:
        def ask(self, question, *, investigate):
            status = statuses[question]
            return SimpleNamespace(
                verdict=SimpleNamespace(
                    truth_status=status,
                    holds=None,
                    flag="uncertain",
                    clingo_reason="",
                    human_answer=status,
                    lnn_consistency=None,
                    lnn_uncertainty=None,
                    origin={"evidence": ["source"]},
                ),
                parsed_entity="entity",
                parsed_predicate="predicate",
                trace=SimpleNamespace(events=[]),
            )

    monkeypatch.setattr("orchestrator.pipeline.Orchestrator", FakeOrchestrator)
    cases = [
        Case(question, status, "test")
        for question, status in statuses.items()
    ]

    traces = build.collect_traces(cases)

    assert [trace["truth_status"] for trace in traces] == ["unknown", "conflicted"]
    assert all(trace["holds"] is None and trace["matched"] for trace in traces)
    assert all(trace["origin"] == {"evidence": ["source"]} for trace in traces)
    assert all("expected_holds" not in trace for trace in traces)


def test_dashboard_hash_changes_when_claim_content_changes():
    empty = KnowledgeGraph()
    with_claim = KnowledgeGraph(
        assertions=[
            Assertion(
                subject="entity",
                predicate="relation",
                object=BooleanValue(value=True),
            )
        ]
    )

    assert build._kg_hash(empty) != build._kg_hash(with_claim)

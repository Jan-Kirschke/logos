from __future__ import annotations

from types import SimpleNamespace

from m1.ir import GroundedTerm
from m3.schema import KnowledgeGraph, Property
from orchestrator import pipeline
from orchestrator.context_workspace import ContextGap, ContextWorkspace, PremiseEntry


class _Grounder:
    def __init__(self, *, grounded: bool = True) -> None:
        self.grounded = grounded
        self.workspaces = []

    def ground(self, surface, config=None, context=None, context_workspace=None):
        if context_workspace is not None:
            self.workspaces.append(context_workspace)
        if config is not None and config.node_type_filter == "entity":
            return GroundedTerm(
                surface=surface,
                symbol_id="bee" if self.grounded else None,
                node_type="entity" if self.grounded else None,
                confidence=1.0 if self.grounded else 0.0,
            )
        return GroundedTerm(
            surface=surface,
            symbol_id="flight_ability",
            node_type="property",
            confidence=1.0,
        )


def _kg() -> KnowledgeGraph:
    return KnowledgeGraph(
        properties={"flight_ability": Property(id="flight_ability", label="flight ability")}
    )


def _patch_pipeline(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "_project_root", lambda: tmp_path)
    monkeypatch.setattr(pipeline, "load_kg", lambda root: _kg())
    monkeypatch.setattr(
        pipeline,
        "parse_to_lir",
        lambda question: SimpleNamespace(
            kind="atom",
            name="flight_ability",
            args=["bee"],
            operands=[],
            model_dump=lambda: {"kind": "atom", "name": "flight_ability", "args": ["bee"]},
        ),
    )


def test_pipeline_keeps_unknown_separate_from_ungrounded_and_serializes_status(
    tmp_path, monkeypatch
):
    _patch_pipeline(monkeypatch, tmp_path)
    monkeypatch.setattr(
        pipeline.kg_tools,
        "query_assertions",
        lambda **kwargs: {
            "truth_status": "unknown",
            "holds": None,
            "reason": "No applicable support exists.",
            "scoped_assertions": [],
            "origin": {},
        },
    )
    monkeypatch.setattr(
        pipeline.kg_tools,
        "query",
        lambda *args, **kwargs: {
            "truth_status": "unknown",
            "holds": None,
            "reason": "No applicable support exists.",
            "origin": {},
        },
    )

    grounded = pipeline.Orchestrator(grounder=_Grounder()).ask(
        "Can bee fly?", run_lnn=False
    )
    ungrounded = pipeline.Orchestrator(grounder=_Grounder(grounded=False)).ask(
        "Can flarble fly?", run_lnn=False
    )
    serialized = grounded.model_dump(mode="json")

    assert grounded.verdict.truth_status == "unknown"
    assert grounded.verdict.holds is None
    assert grounded.verdict.flag == "uncertain"
    assert serialized["verdict"]["truth_status"] == "unknown"
    assert ungrounded.verdict.truth_status is None
    assert ungrounded.verdict.holds is None
    assert ungrounded.verdict.flag == "ungrounded"


def test_pipeline_passes_one_workspace_through_answer_trace_and_grounding(tmp_path, monkeypatch):
    _patch_pipeline(monkeypatch, tmp_path)
    calls = []
    monkeypatch.setattr(
        pipeline.kg_tools,
        "query_assertions",
        lambda **kwargs: calls.append(kwargs) or {
            "truth_status": "unknown", "holds": None, "reason": "unknown", "origin": {}
        },
    )
    premise = PremiseEntry(id="premise_1", statement="bee flies", kind="unknown")
    workspace = ContextWorkspace(
        id="context_1",
        question="Can bee fly?",
        kg_version="kg_v1",
        premises=[premise],
        gaps=[ContextGap(
            id="gap_1", description="Missing evidence", premise_id=premise.id, reason="unknown"
        )],
    )
    grounder = _Grounder()

    answer = pipeline.Orchestrator(grounder=grounder).ask(
        "Can bee fly?", run_lnn=False, context_workspace=workspace
    )

    assert grounder.workspaces == [workspace, workspace]
    assert calls[0]["context_id"] == workspace.id
    assert answer.context_id == answer.trace.context_id == workspace.id
    assert answer.workspace_status == "open"
    assert answer.premise_statuses == [{"premise_id": premise.id, "status": "unknown"}]
    assert answer.open_gaps == [{"gap_id": "gap_1", "reason": "unknown"}]


def test_pipeline_passes_explicit_time_and_context_to_direct_query(tmp_path, monkeypatch):
    _patch_pipeline(monkeypatch, tmp_path)
    calls = []

    def direct_query(**kwargs):
        calls.append(kwargs)
        return {
            "truth_status": "confirmed",
            "holds": True,
            "reason": "Matching support exists.",
            "scoped_assertions": [],
            "origin": {"evidence": []},
        }

    monkeypatch.setattr(pipeline.kg_tools, "query_assertions", direct_query)
    monkeypatch.setattr(
        pipeline.kg_tools,
        "query",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("structured queries must not fall back to ASP")
        ),
    )

    answer = pipeline.Orchestrator(grounder=_Grounder()).ask(
        "Can bee fly?",
        run_lnn=False,
        structured_query=True,
        conditions=[{"key": "season", "value": {"kind": "boolean", "value": True}}],
        known_at="2025-01-01T00:00:00Z",
        valid_at={"value": "2020", "precision": "year"},
        context_id="ctx_123",
    )

    assert answer.verdict.truth_status == "confirmed"
    assert answer.context_id == "ctx_123"
    assert answer.trace.context_id == "ctx_123"
    assert answer.verdict.holds is True
    assert calls[0]["subject"] == "bee"
    assert calls[0]["predicate"] == "flight_ability"
    assert calls[0]["conditions"][0]["key"] == "season"
    assert calls[0]["known_at"] == "2025-01-01T00:00:00Z"
    assert calls[0]["valid_at"]["value"] == "2020"
    assert calls[0]["context_id"] == "ctx_123"

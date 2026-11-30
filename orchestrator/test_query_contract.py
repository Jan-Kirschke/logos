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


def _context_kg() -> KnowledgeGraph:
    from m3.schema import Assertion, BooleanValue, Concept, Entity

    return KnowledgeGraph(
        concepts={"insect": Concept(id="insect", label="Insect")},
        entities={"bee": Entity(id="bee", instanceOf="insect")},
        properties={
            "flight_ability": Property(id="flight_ability", label="flight ability"),
            "season": Property(id="season", label="season", object_type="boolean"),
        },
        assertions=[
            Assertion(
                subject="bee",
                predicate="flight_ability",
                object=BooleanValue(value=True),
            )
        ],
    )


def test_ask_with_context_shares_parsing_grounding_and_structured_query_and_replays(
    tmp_path, monkeypatch
):
    from datetime import UTC, datetime

    from m1.ir import GroundingCandidate
    from m3.query import query_assertions as eval_assertions
    from orchestrator.context_workspace import WorkspaceStore, stable_id

    kg = _context_kg()
    parse_calls = []
    ground_calls = []

    class _CountingGrounder:
        def ground(self, surface, config=None, context=None, context_workspace=None):
            ground_calls.append(surface)
            if config is not None and config.node_type_filter == "entity":
                return GroundedTerm(
                    surface=surface, symbol_id="bee", node_type="entity", confidence=1.0
                )
            return GroundedTerm(
                surface=surface,
                symbol_id="flight_ability",
                node_type="property",
                confidence=1.0,
                candidates=[
                    GroundingCandidate(
                        node_id="flight_ability",
                        node_type="property",
                        text="flight ability",
                        distance=0.0,
                    )
                ],
            )

    monkeypatch.setattr(pipeline, "_project_root", lambda: tmp_path)
    monkeypatch.setattr(pipeline, "load_kg", lambda root: kg)
    monkeypatch.setattr(
        pipeline,
        "parse_to_lir",
        lambda question: parse_calls.append(question)
        or SimpleNamespace(
            kind="atom",
            name="flight_ability",
            args=["bee"],
            operands=[],
            model_dump=lambda: {"kind": "atom", "name": "flight_ability", "args": ["bee"]},
        ),
    )
    monkeypatch.setattr(
        pipeline.kg_tools,
        "query_assertions",
        lambda **kwargs: eval_assertions(
            kg,
            subject=kwargs["subject"],
            predicate=kwargs["predicate"],
            conditions=[],
            context_id=kwargs.get("context_id"),
        ).model_dump(mode="json"),
    )

    workspace_dir = tmp_path / "workspaces"
    before_kg = kg.model_dump(mode="json")
    result = pipeline.Orchestrator(grounder=_CountingGrounder()).ask_with_context(
        "Does bee flight_ability?",
        conditions=[{"key": "season", "value": {"kind": "boolean", "value": True}}],
        known_at="2025-01-01T00:00:00Z",
        valid_at={"value": "2020", "precision": "year"},
        workspace_dir=workspace_dir,
    )

    assert parse_calls == ["Does bee flight_ability?"]
    assert ground_calls == ["bee", "flight_ability"]
    assert result.ok is True
    assert result.status == "ok"
    assert result.structured_query is not None
    assert result.structured_query.subject == "bee"
    assert result.structured_query.predicate == "flight_ability"
    assert result.structured_query.conditions[0].key == "season"
    assert result.structured_query.known_at == datetime(2025, 1, 1, tzinfo=UTC)
    assert result.structured_query.valid_at.value == "2020"
    assert result.answer.parsed_entity == "bee"
    assert result.answer.parsed_predicate == "flight_ability"
    assert result.answer.context_id == result.context_id
    assert result.workspace is not None
    assert result.workspace.kg_version == stable_id("kg", before_kg)
    assert kg.model_dump(mode="json") == before_kg

    replayed = WorkspaceStore(workspace_dir).load(result.context_id, result.fingerprint)
    assert replayed == result.workspace


def test_ask_with_context_never_saves_snapshot_on_parse_grounding_query_or_storage_errors(
    tmp_path, monkeypatch
):
    from m1.ir import GroundingCandidate
    from m3.schema import DefeasibleRule
    from orchestrator import context_workspace

    kg = _context_kg()
    kg.rules["birds_fly"] = DefeasibleRule(
        id="birds_fly",
        strength="default",
        antecedent_concept="insect",
        ab_marker="ab_fly",
        consequent_predicate="can_fly",
        description="Insects fly.",
    )
    monkeypatch.setattr(pipeline, "_project_root", lambda: tmp_path)
    monkeypatch.setattr(pipeline, "load_kg", lambda root: kg)
    monkeypatch.setattr(
        pipeline,
        "parse_to_lir",
        lambda question: SimpleNamespace(
            kind="atom",
            name=question.lower().replace(" ", "_"),
            args=None,
            operands=None,
            model_dump=lambda: {"kind": "atom", "name": question},
        ),
    )

    workspace_dir = tmp_path / "workspaces"

    # 1. Parser error
    parse_err = pipeline.Orchestrator(grounder=_Grounder()).ask_with_context(
        "Tell me about bee", workspace_dir=workspace_dir
    )
    assert parse_err.ok is False
    assert parse_err.status == "parse_error"
    assert parse_err.context_id is None
    assert parse_err.fingerprint is None
    assert not workspace_dir.exists()

    # 2. Grounding error (ambiguous candidates)
    class _AmbiguousGrounder:
        def ground(self, surface, config=None, context=None):
            if config is not None and config.node_type_filter == "entity":
                return GroundedTerm(
                    surface=surface, symbol_id="bee", node_type="entity", confidence=1.0
                )
            return GroundedTerm(
                surface=surface,
                symbol_id=None,
                node_type=None,
                confidence=0.5,
                candidates=[
                    GroundingCandidate(
                        node_id="flight_ability",
                        node_type="property",
                        text="flight ability",
                        distance=0.2,
                    ),
                    GroundingCandidate(
                        node_id="season",
                        node_type="property",
                        text="season",
                        distance=0.21,
                    ),
                ],
            )

    ground_err = pipeline.Orchestrator(grounder=_AmbiguousGrounder()).ask_with_context(
        "Does bee fly?", workspace_dir=workspace_dir
    )
    assert ground_err.ok is False
    assert ground_err.status == "grounding_error"
    assert ground_err.clarification is not None
    assert len(ground_err.clarification["predicate_candidates"]) == 2
    assert ground_err.context_id is None
    assert ground_err.fingerprint is None
    assert not workspace_dir.exists()

    # 3a. Query error: grounded to a concept without relation type or rule
    class _ConceptGrounder:
        def ground(self, surface, config=None, context=None):
            if config is not None and config.node_type_filter == "entity":
                return GroundedTerm(
                    surface=surface, symbol_id="bee", node_type="entity", confidence=1.0
                )
            return GroundedTerm(
                surface=surface,
                symbol_id="insect",
                node_type="concept",
                confidence=1.0,
            )

    concept_err = pipeline.Orchestrator(grounder=_ConceptGrounder()).ask_with_context(
        "Is bee an insect?", workspace_dir=workspace_dir
    )
    assert concept_err.ok is False
    assert concept_err.status == "query_error"
    assert "relation" in (concept_err.error or "")
    assert concept_err.context_id is None
    assert concept_err.fingerprint is None
    assert not workspace_dir.exists()

    # 3b. Query error: invalid or unknown scope parameters fail closed without saving
    unknown_loc = pipeline.Orchestrator(grounder=_Grounder()).ask_with_context(
        "Does bee flight_ability?", location="missing_region", workspace_dir=workspace_dir
    )
    assert unknown_loc.ok is False
    assert unknown_loc.status == "query_error"
    assert unknown_loc.context_id is None
    assert unknown_loc.fingerprint is None
    assert not workspace_dir.exists()

    naive_time = pipeline.Orchestrator(grounder=_Grounder()).ask_with_context(
        "Does bee flight_ability?", known_at="2025-01-01", workspace_dir=workspace_dir
    )
    assert naive_time.ok is False
    assert naive_time.status == "query_error"
    assert not workspace_dir.exists()

    # 3c. Query error: downstream query_assertions fails
    monkeypatch.setattr(
        pipeline.kg_tools,
        "query_assertions",
        lambda **kwargs: {"error": "query backend error"},
    )
    query_err = pipeline.Orchestrator(grounder=_Grounder()).ask_with_context(
        "Does bee flight_ability?", workspace_dir=workspace_dir
    )
    assert query_err.ok is False
    assert query_err.status == "query_error"
    assert query_err.error == "query backend error"
    assert query_err.context_id is None
    assert query_err.fingerprint is None
    assert not workspace_dir.exists()

    # 4. Storage error: WorkspaceStore.save fails cleanly
    monkeypatch.setattr(
        pipeline.kg_tools,
        "query_assertions",
        lambda **kwargs: {
            "truth_status": "confirmed",
            "holds": True,
            "reason": "ok",
            "origin": {},
        },
    )

    class _FailingStore:
        def __init__(self, root):
            self.root = root

        def save(self, workspace):
            raise OSError("disk full")

    monkeypatch.setattr(context_workspace, "WorkspaceStore", _FailingStore)
    storage_err = pipeline.Orchestrator(grounder=_Grounder()).ask_with_context(
        "Does bee flight_ability?", workspace_dir=workspace_dir
    )
    assert storage_err.ok is False
    assert storage_err.status == "storage_error"
    assert "disk full" in (storage_err.error or "")
    assert storage_err.context_id is None
    assert storage_err.fingerprint is None


def test_ask_with_context_records_defeasible_rule_derivations_and_blocked_defaults(
    tmp_path, monkeypatch
):
    from m3.schema import Concept, DefeasibleRule, Entity, KnowledgeGraph
    from orchestrator.context_workspace import WorkspaceStore

    kg = KnowledgeGraph(
        concepts={"bird": Concept(id="bird", label="Bird")},
        entities={
            "white_stork": Entity(id="white_stork", labels=["White Stork"], instanceOf="bird"),
            "chicken_hen": Entity(
                id="chicken_hen",
                labels=["Chicken"],
                instanceOf="bird",
                abnormalFor=["birds_fly"],
            ),
        },
        rules={
            "birds_fly": DefeasibleRule(
                id="birds_fly",
                strength="default",
                antecedent_concept="bird",
                ab_marker="ab_fly",
                consequent_predicate="can_fly",
                description="Birds typically fly.",
            )
        },
    )

    class _RuleGrounder:
        def ground(self, surface, config=None, context=None):
            if config is not None and config.node_type_filter == "entity":
                eid = "chicken_hen" if "chicken" in surface.lower() else "white_stork"
                return GroundedTerm(surface=surface, symbol_id=eid, node_type="entity", confidence=1.0)
            return GroundedTerm(
                surface=surface, symbol_id="birds_fly", node_type="defeasible_rule", confidence=1.0
            )

    monkeypatch.setattr(pipeline, "_project_root", lambda: tmp_path)
    monkeypatch.setattr(pipeline, "load_kg", lambda root: kg)
    monkeypatch.setattr(
        pipeline,
        "parse_to_lir",
        lambda question: SimpleNamespace(
            kind="atom", name=question.lower().replace(" ", "_"), args=None, operands=None,
            model_dump=lambda: {"kind": "atom", "name": question},
        ),
    )

    def _fake_query(predicate, entity=None):
        if predicate == "can_fly" and entity == "white_stork":
            return {
                "predicate": "can_fly",
                "entity": "white_stork",
                "holds": True,
                "truth_status": "confirmed",
                "reason": "white_stork satisfies default rule 'birds_fly'.",
                "origin": {"assertion_ids": [], "rule_ids": ["birds_fly"]},
            }
        return {
            "predicate": predicate,
            "entity": entity,
            "holds": None,
            "truth_status": "unknown",
            "reason": "No stable model supports either polarity.",
            "origin": {"assertion_ids": [], "rule_ids": []},
        }

    monkeypatch.setattr(pipeline.kg_tools, "query", _fake_query)

    before_kg = kg.model_dump(mode="json")
    orc = pipeline.Orchestrator(grounder=_RuleGrounder())
    workspace_dir = tmp_path / "workspaces"

    confirmed = orc.ask_with_context("Can white stork fly?", workspace_dir=workspace_dir)
    assert confirmed.ok is True
    assert confirmed.answer.verdict.truth_status == "confirmed"
    assert confirmed.answer.verdict.holds is True
    assert confirmed.workspace is not None
    assert confirmed.workspace.premises[0].kind == "derived"
    assert confirmed.workspace.premises[0].status == "confirmed"
    assert confirmed.workspace.evidence == []
    assert confirmed.workspace.global_assertion_ids == []
    assert confirmed.workspace.gaps == []
    assert confirmed.workspace.analysis_status == "complete"

    blocked = orc.ask_with_context("Can chicken fly?", workspace_dir=workspace_dir)
    assert blocked.ok is True
    assert blocked.answer.verdict.truth_status == "unknown"
    assert blocked.answer.verdict.holds is None
    assert blocked.workspace is not None
    assert blocked.workspace.premises[0].kind == "unknown"
    assert blocked.workspace.premises[0].status == "unknown"
    assert blocked.workspace.gaps[0].reason == "unknown"
    assert "ab_fly" in blocked.workspace.gaps[0].description
    assert blocked.workspace.evidence == []
    assert blocked.workspace.analysis_status == "incomplete"

    scoped_rule = orc.ask_with_context(
        "Can white stork fly?",
        known_at="2025-01-01T00:00:00Z",
        workspace_dir=workspace_dir,
    )
    assert scoped_rule.ok is True
    assert scoped_rule.answer.verdict.truth_status == "unknown"
    assert scoped_rule.answer.verdict.holds is None
    assert scoped_rule.workspace is not None
    assert scoped_rule.workspace.gaps[0].reason == "scope_mismatch"

    replayed = WorkspaceStore(workspace_dir).load(confirmed.context_id, confirmed.fingerprint)
    assert replayed == confirmed.workspace
    assert kg.model_dump(mode="json") == before_kg


def test_ask_with_context_filters_assertions_by_location_and_time_scope(tmp_path, monkeypatch):
    from m3.query import query_assertions as eval_assertions
    from m3.schema import Assertion, AssertionCondition, BooleanValue, Concept, Entity, EntityValue

    kg = KnowledgeGraph(
        concepts={"insect": Concept(id="insect", label="Insect"), "place": Concept(id="place", label="Place")},
        entities={
            "bee": Entity(id="bee", instanceOf="insect"),
            "place_a": Entity(id="place_a", labels=["Place A"], instanceOf="place"),
            "place_b": Entity(id="place_b", labels=["Place B"], instanceOf="place"),
        },
        properties={
            "flight_ability": Property(id="flight_ability", label="flight ability"),
            "located_in": Property(
                id="located_in", label="located in", object_type="entity", object_types=["place"]
            ),
        },
        assertions=[
            Assertion(
                subject="bee",
                predicate="flight_ability",
                object=BooleanValue(value=True),
                conditions=[AssertionCondition(key="located_in", value=EntityValue(entity_id="place_a"))],
            )
        ],
    )

    monkeypatch.setattr(pipeline, "_project_root", lambda: tmp_path)
    monkeypatch.setattr(pipeline, "load_kg", lambda root: kg)
    monkeypatch.setattr(
        pipeline,
        "parse_to_lir",
        lambda question: SimpleNamespace(
            kind="atom", name=question.lower().replace(" ", "_"), args=None, operands=None,
            model_dump=lambda: {"kind": "atom", "name": question},
        ),
    )
    monkeypatch.setattr(
        pipeline.kg_tools,
        "query_assertions",
        lambda **kwargs: eval_assertions(
            kg,
            subject=kwargs["subject"],
            predicate=kwargs["predicate"],
            conditions=[AssertionCondition.model_validate(c) for c in (kwargs.get("conditions") or [])],
            context_id=kwargs.get("context_id"),
        ).model_dump(mode="json"),
    )

    orc = pipeline.Orchestrator(grounder=_Grounder())
    workspace_dir = tmp_path / "workspaces"

    in_place_a = orc.ask_with_context(
        "Does bee flight_ability?", location="Place A", workspace_dir=workspace_dir
    )
    assert in_place_a.ok is True
    assert in_place_a.answer.verdict.truth_status == "confirmed"
    assert in_place_a.answer.verdict.holds is True
    assert in_place_a.workspace is not None
    assert in_place_a.workspace.scope.location == "place_a"

    in_place_b = orc.ask_with_context(
        "Does bee flight_ability?", location="place_b", workspace_dir=workspace_dir
    )
    assert in_place_b.ok is True
    assert in_place_b.answer.verdict.truth_status == "unknown"
    assert in_place_b.answer.verdict.holds is None
    assert in_place_b.workspace is not None
    assert in_place_b.workspace.scope.location == "place_b"
    assert in_place_b.workspace.premises[0].status == "unknown"

    bad_location = orc.ask_with_context(
        "Does bee flight_ability?", location="atlantis", workspace_dir=workspace_dir
    )
    assert bad_location.ok is False
    assert bad_location.status == "query_error"
    assert bad_location.context_id is None
    assert bad_location.fingerprint is None



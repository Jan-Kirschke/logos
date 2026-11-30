import asyncio
import json

from m1.ir import GroundedTerm, GroundingCandidate
from m3 import mcp_server, tools
from orchestrator import pipeline
from orchestrator.context_workspace import ContextWorkspace, WorkspaceStore


def test_mcp_context_report_returns_a_stored_snapshot(tmp_path, monkeypatch):
    workspace = ContextWorkspace(id="mcp_context", question="Question", kg_version="kg_v1")
    saved = WorkspaceStore(tmp_path).save(workspace)
    monkeypatch.setattr(
        "orchestrator.context_workspace.default_workspace_dir", lambda: tmp_path
    )

    result = mcp_server.context_workspace_report(workspace.id, saved.fingerprint)

    assert result["context_id"] == workspace.id
    assert result["fingerprint"] == saved.fingerprint


def test_mcp_registers_ask_with_context_schema_and_existing_tools():
    registered = {tool.name: tool for tool in asyncio.run(mcp_server.mcp.list_tools())}

    assert {
        "search_kg",
        "get_node",
        "list_concepts",
        "list_rules",
        "query",
        "query_assertions",
        "ask_with_context",
        "context_workspace_report",
        "query_cypher",
    } <= set(registered)
    schema = registered["ask_with_context"].inputSchema
    assert schema["properties"]["question"]["type"] == "string"
    assert {"known_at", "valid_at", "location"} <= set(schema["properties"])
    assert schema["required"] == ["question"]


def test_mcp_ask_with_context_creates_snapshot_and_retrieves_report(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(
        "orchestrator.context_workspace.default_workspace_dir", lambda: tmp_path
    )
    pipeline._default_orchestrator.cache_clear()

    result = mcp_server.ask_with_context("Does pingu swims?")
    encoded = json.dumps(result)
    assert encoded

    assert result["ok"] is True
    assert result["status"] == "ok"
    assert result["truth_status"] == "confirmed"
    assert result["holds"] is True
    assert result["context_id"]
    assert result["fingerprint"]
    assert result["workspace_summary"]["context_id"] == result["context_id"]
    assert result["workspace_summary"]["fingerprint"] == result["fingerprint"]
    assert "pingu" in result["workspace_summary"]["entity_ids"]

    report = mcp_server.context_workspace_report(
        result["context_id"], result["fingerprint"]
    )
    assert report["context_id"] == result["context_id"]
    assert report["fingerprint"] == result["fingerprint"]
    assert report["question"] == "Does pingu swims?"
    assert report["premises"][0]["status"] == "confirmed"

    unknown_result = mcp_server.ask_with_context("Does tweety swims?")
    assert unknown_result["ok"] is True
    assert unknown_result["truth_status"] == "unknown"
    assert unknown_result["holds"] is None
    unknown_report = mcp_server.context_workspace_report(
        unknown_result["context_id"], unknown_result["fingerprint"]
    )
    assert unknown_report["premises"][0]["status"] == "unknown"


def test_mcp_ask_with_context_supports_defeasible_rules_and_blocked_exceptions(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(
        "orchestrator.context_workspace.default_workspace_dir", lambda: tmp_path
    )
    pipeline._default_orchestrator.cache_clear()

    stork = mcp_server.ask_with_context("Can white stork fly?")
    assert json.dumps(stork)
    assert stork["ok"] is True
    assert stork["truth_status"] == "confirmed"
    assert stork["holds"] is True
    assert stork["workspace_summary"]["evidence_count"] == 0
    assert stork["workspace_summary"]["premises"][0]["kind"] == "derived"
    assert stork["workspace_summary"]["premises"][0]["status"] == "confirmed"

    stork_report = mcp_server.context_workspace_report(
        stork["context_id"], stork["fingerprint"]
    )
    assert stork_report["evidence"] == []
    assert stork_report["premises"][0]["kind"] == "derived"

    chicken = mcp_server.ask_with_context("Can chicken fly?")
    assert chicken["ok"] is True
    assert chicken["truth_status"] == "unknown"
    assert chicken["holds"] is None
    assert chicken["workspace_summary"]["premises"][0]["status"] == "unknown"
    assert any("ab_fly" in gap["description"] for gap in chicken["workspace_summary"]["open_gaps"])

    model_s = mcp_server.ask_with_context("Does model_s burns_fuel?")
    assert model_s["ok"] is True
    assert model_s["truth_status"] == "unknown"
    assert model_s["holds"] is None
    assert any(
        "ab_burns_fuel" in gap["description"] for gap in model_s["workspace_summary"]["open_gaps"]
    )


def test_mcp_ask_with_context_handles_location_and_time_scopes_safely(tmp_path, monkeypatch):
    from datetime import UTC, datetime

    from m3.schema import (
        Assertion,
        AssertionCondition,
        AssertionRevision,
        BooleanValue,
        Concept,
        DateBoundary,
        DatePoint,
        Entity,
        EntityValue,
        IntervalValidity,
        KnowledgeGraph,
        Property,
    )

    t1 = datetime(2024, 1, 1, tzinfo=UTC)
    t2 = datetime(2025, 1, 1, tzinfo=UTC)
    a1 = Assertion(
        subject="pingu",
        predicate="swims",
        object=BooleanValue(value=True),
        conditions=[AssertionCondition(key="located_in", value=EntityValue(entity_id="place_a"))],
        validity=IntervalValidity(
            valid_from=DateBoundary(state="date", value=DatePoint(value="2020-01-01", precision="day")),
            valid_to=DateBoundary(state="date", value=DatePoint(value="2022-01-01", precision="day")),
        ),
    )
    a2 = Assertion(
        subject="pingu",
        predicate="swims",
        object=BooleanValue(value=True),
        polarity="negative",
        conditions=[AssertionCondition(key="located_in", value=EntityValue(entity_id="place_a"))],
        validity=IntervalValidity(
            valid_from=DateBoundary(state="date", value=DatePoint(value="2020-01-01", precision="day")),
            valid_to=DateBoundary(state="date", value=DatePoint(value="2022-01-01", precision="day")),
        ),
    )
    kg = KnowledgeGraph(
        concepts={"bird": Concept(id="bird", label="Bird"), "place": Concept(id="place", label="Place")},
        entities={
            "pingu": Entity(id="pingu", instanceOf="bird"),
            "place_a": Entity(id="place_a", labels=["Antarctica"], instanceOf="place"),
            "place_b": Entity(id="place_b", labels=["Sahara"], instanceOf="place"),
        },
        properties={
            "swims": Property(id="swims", label="ability to swim"),
            "located_in": Property(
                id="located_in", label="located in", object_type="entity", object_types=["place"]
            ),
        },
        assertions=[a1, a2],
        revisions=[
            AssertionRevision(assertion_id=a1.id, recorded_at=t1, decision="accepted", reason="r1"),
            AssertionRevision(
                assertion_id=a2.id, recorded_at=t2, decision="accepted", reason="r2", supersedes=[a1.id]
            ),
        ],
    )

    class _Grounder:
        def ground(self, surface, config=None, context=None):
            if config is not None and config.node_type_filter == "entity":
                return GroundedTerm(surface=surface, symbol_id="pingu", node_type="entity", confidence=1.0)
            return GroundedTerm(surface=surface, symbol_id="swims", node_type="property", confidence=1.0)

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr("orchestrator.context_workspace.default_workspace_dir", lambda: tmp_path)
    monkeypatch.setattr(pipeline, "load_kg", lambda root: kg)
    monkeypatch.setattr(tools, "_runtime_kg", lambda: kg)
    monkeypatch.setattr(pipeline, "_default_orchestrator", lambda: pipeline.Orchestrator(grounder=_Grounder()))

    confirmed = mcp_server.ask_with_context(
        "Does pingu swims?",
        known_at="2024-06-01T00:00:00Z",
        valid_at={"value": "2021", "precision": "year"},
        location="Antarctica",
    )
    assert confirmed["ok"] is True
    assert confirmed["truth_status"] == "confirmed"
    assert confirmed["holds"] is True
    assert confirmed["workspace_summary"]["scope"]["location"] == "place_a"

    refuted = mcp_server.ask_with_context(
        "Does pingu swims?",
        known_at="2025-06-01T00:00:00Z",
        valid_at={"value": "2021", "precision": "year"},
        location="place_a",
    )
    assert refuted["ok"] is True
    assert refuted["truth_status"] == "refuted"
    assert refuted["holds"] is False

    wrong_place = mcp_server.ask_with_context(
        "Does pingu swims?",
        known_at="2024-06-01T00:00:00Z",
        valid_at={"value": "2021", "precision": "year"},
        location="Sahara",
    )
    assert wrong_place["ok"] is True
    assert wrong_place["truth_status"] == "unknown"
    assert wrong_place["holds"] is None

    before_count = len(list(tmp_path.rglob("*.json")))
    bad_location = mcp_server.ask_with_context("Does pingu swims?", location="nonexistent_place")
    bad_known = mcp_server.ask_with_context("Does pingu swims?", known_at="2024-06-01")
    bad_valid = mcp_server.ask_with_context(
        "Does pingu swims?", valid_at={"value": "not-a-date", "precision": "day"}
    )
    for failed in (bad_location, bad_known, bad_valid):
        assert failed["ok"] is False
        assert failed["status"] == "query_error"
        assert failed["context_id"] is None
        assert failed["fingerprint"] is None
    assert len(list(tmp_path.rglob("*.json"))) == before_count


def test_mcp_ask_with_context_confirms_canonical_assertions_and_replays_report(
    tmp_path, monkeypatch
):
    from m3.schema import Assertion, BooleanValue, Concept, Entity, KnowledgeGraph, Property

    kg = KnowledgeGraph(
        concepts={"bird": Concept(id="bird", label="Bird")},
        entities={"pingu": Entity(id="pingu", instanceOf="bird")},
        properties={"swims": Property(id="swims", label="ability to swim")},
        assertions=[
            Assertion(
                subject="pingu",
                predicate="swims",
                object=BooleanValue(value=True),
            )
        ],
    )

    class _Grounder:
        def ground(self, surface, config=None, context=None):
            if config is not None and config.node_type_filter == "entity":
                return GroundedTerm(
                    surface=surface, symbol_id="pingu", node_type="entity", confidence=1.0
                )
            return GroundedTerm(
                surface=surface, symbol_id="swims", node_type="property", confidence=1.0
            )

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(
        "orchestrator.context_workspace.default_workspace_dir", lambda: tmp_path
    )
    monkeypatch.setattr(pipeline, "load_kg", lambda root: kg)
    monkeypatch.setattr(tools, "_runtime_kg", lambda: kg)
    monkeypatch.setattr(
        pipeline,
        "_default_orchestrator",
        lambda: pipeline.Orchestrator(grounder=_Grounder()),
    )

    result = mcp_server.ask_with_context("Does pingu swims?")
    assert json.dumps(result)
    assert result["ok"] is True
    assert result["truth_status"] == "confirmed"
    assert result["holds"] is True
    assert result["workspace_summary"]["workspace_status"] == "open"
    assert result["workspace_summary"]["analysis_status"] == "complete"

    report = mcp_server.context_workspace_report(
        result["context_id"], result["fingerprint"]
    )
    assert report["context_id"] == result["context_id"]
    assert report["fingerprint"] == result["fingerprint"]
    assert report["premises"][0]["status"] == "confirmed"


def test_mcp_ask_with_context_rejects_unsupported_and_ambiguous_questions_without_saving(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(
        "orchestrator.context_workspace.default_workspace_dir", lambda: tmp_path
    )
    pipeline._default_orchestrator.cache_clear()

    unsupported = mcp_server.ask_with_context("Tell me about pingu")
    assert json.dumps(unsupported)
    assert unsupported["ok"] is False
    assert unsupported["status"] == "parse_error"
    assert unsupported["context_id"] is None
    assert unsupported["fingerprint"] is None
    assert list(tmp_path.iterdir()) == []

    empty = tools.ask_with_context("   ")
    assert empty["ok"] is False
    assert empty["status"] == "parse_error"
    assert empty["context_id"] is None
    assert list(tmp_path.iterdir()) == []

    class _AmbiguousGrounder:
        def ground(self, surface, config=None, context=None):
            if config is not None and config.node_type_filter == "entity":
                return GroundedTerm(
                    surface=surface, symbol_id="pingu", node_type="entity", confidence=1.0
                )
            return GroundedTerm(
                surface=surface,
                symbol_id=None,
                node_type=None,
                confidence=0.5,
                candidates=[
                    GroundingCandidate(
                        node_id="swims", node_type="property", text="ability to swim", distance=0.2
                    ),
                    GroundingCandidate(
                        node_id="flight_ability",
                        node_type="property",
                        text="ability to fly",
                        distance=0.21,
                    ),
                ],
            )

    monkeypatch.setattr(
        pipeline,
        "_default_orchestrator",
        lambda: pipeline.Orchestrator(grounder=_AmbiguousGrounder()),
    )
    ambiguous = mcp_server.ask_with_context("Does pingu move?")
    assert json.dumps(ambiguous)
    assert ambiguous["ok"] is False
    assert ambiguous["status"] == "grounding_error"
    assert ambiguous["context_id"] is None
    assert ambiguous["fingerprint"] is None
    assert len(ambiguous["clarification"]["predicate_candidates"]) == 2
    assert list(tmp_path.iterdir()) == []


def test_existing_mcp_tools_remain_backward_compatible():
    node = mcp_server.get_node("pingu")
    concepts = mcp_server.list_concepts()
    rules = mcp_server.list_rules()
    symbolic = mcp_server.query("has_swims", "pingu")
    direct = mcp_server.query_assertions("pingu", "swims")
    unknown_direct = mcp_server.query_assertions("tweety", "swims")

    assert node["node_type"] == "entity"
    assert "animal" in concepts["roots"]
    assert rules["total"] >= 2
    assert symbolic["truth_status"] == "confirmed"
    assert symbolic["holds"] is True
    assert direct["truth_status"] == "confirmed"
    assert direct["holds"] is True
    assert unknown_direct["truth_status"] == "unknown"
    assert unknown_direct["holds"] is None


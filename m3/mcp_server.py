"""MCP server (stdio) wrapping m3/tools.py.

Run as:  uv run python -m m3.mcp_server
See README for Claude Code integration. DOCS.md 2.2.9.
"""

from __future__ import annotations

import contextlib
import sys

from mcp.server.fastmcp import FastMCP

from . import tools

mcp = FastMCP("logos-kg")


@mcp.tool(
    description=(
        "Semantic search over the Logos knowledge graph. Returns the KG "
        "nodes (concepts, entities, properties) whose descriptions are "
        "nearest to the query in embedding space. Use this when you have "
        "a natural-language hint and need to ground it to specific KG IDs."
    )
)
def search_kg(query: str, limit: int = 10, node_type: str | None = None) -> dict:
    """Args:
        query: Natural-language description of what to find.
        limit: Maximum hits to return (default 10).
        node_type: Optional filter -- 'concept', 'entity', or 'property'.
    """
    return tools.search_kg(query, limit=limit, node_type=node_type)


@mcp.tool(
    description=(
        "Return the full structured detail of a single KG node by ID. "
        "Use after search_kg to drill into a hit, or when you already "
        "know the node_id you want."
    )
)
def get_node(node_id: str) -> dict:
    """Args:
        node_id: The KG identifier (e.g. 'pingu', 'bird', 'birds_fly').
    """
    return tools.get_node(node_id)


@mcp.tool(
    description=(
        "Return the concept hierarchy: which concepts exist, which are "
        "root concepts (no parent), and the direct subclass mapping."
    )
)
def list_concepts() -> dict:
    return tools.list_concepts()


@mcp.tool(
    description=(
        "Return all defeasible rules in the KG with their structure "
        "(antecedent concept, consequent predicate, ab-marker) and the "
        "list of entities currently flagged as exceptions."
    )
)
def list_rules() -> dict:
    return tools.list_rules()


@mcp.tool(
    description=(
        "Run symbolic inference. Focused queries return a four-state "
        "truth_status, nullable holds, reason, and assertion/rule provenance. "
        "A missing derivation is unknown, not false. Without an entity, "
        "returns only entities positively supported in every stable model."
    )
)
def query(predicate: str, entity: str | None = None) -> dict:
    """Args:
        predicate: Predicate name (e.g. 'can_fly', 'live_birth', 'bird').
        entity: Optional entity ID for a focused yes/no answer.
    """
    return tools.query(predicate, entity=entity)


@mcp.tool(
    description=(
        "Query direct canonical assertions by subject and relation, optionally "
        "constrained by a typed object, conditions, knowledge time, and validity "
        "time. Returns confirmed/refuted/unknown/conflicted, nullable holds, "
        "evidence passages, immutable source versions, and derivation references."
    )
)
def query_assertions(
    subject: str,
    predicate: str,
    object_value: dict | None = None,
    conditions: list[dict] | None = None,
    known_at: str | None = None,
    valid_at: dict | None = None,
) -> dict:
    return tools.query_assertions(
        subject,
        predicate,
        object_value=object_value,
        conditions=conditions,
        known_at=known_at,
        valid_at=valid_at,
    )


@mcp.tool(
    description=(
        "Answer a supported natural-language question (direct KG property or "
        "defeasible rule), create and save a reproducible Context Workspace "
        "snapshot, and return the answer status, compact workspace summary, "
        "context_id, and SHA-256 fingerprint. Optional known_at, valid_at, and "
        "location parameters scope the workspace and fail closed without saving "
        "when invalid or unknown."
    )
)
def ask_with_context(
    question: str,
    known_at: str | None = None,
    valid_at: dict | None = None,
    location: str | None = None,
) -> dict:
    """Args:
        question: Supported EN/DE natural-language yes/no question about a KG entity and property or defeasible rule.
        known_at: Optional ISO-8601 timestamp with timezone (e.g. '2025-01-01T00:00:00Z').
        valid_at: Optional DatePoint dict (e.g. {'value': '2020', 'precision': 'year'}).
        location: Optional KG entity ID or label for 'located_in' filtering.
    """
    with contextlib.redirect_stdout(sys.stderr):
        return tools.ask_with_context(
            question,
            known_at=known_at,
            valid_at=valid_at,
            location=location,
        )


@mcp.tool(
    description=(
        "Read a stored Context Workspace snapshot by context ID and SHA-256 fingerprint. "
        "Returns premise statuses, source references, counterevidence and open gaps; "
        "does not return document passages or credentials."
    )
)
def context_workspace_report(context_id: str, fingerprint: str) -> dict:
    from orchestrator.context_workspace import (
        WorkspaceStore,
        context_report,
        default_workspace_dir,
    )

    workspace = WorkspaceStore(default_workspace_dir()).load(context_id, fingerprint)
    return context_report(workspace, fingerprint=fingerprint)


@mcp.tool(
    description=(
        "Run a READ-ONLY Cypher query against the KuzuDB graph. Schema: "
        "node tables Concept(id, label, description), Entity(id, labels, "
        "description), Property(id, label, description), DefeasibleRule"
        "(id, strength, ab_marker, antecedent_concept, consequent_"
        "predicate, description, sources), Assertion, AssertionRevision, "
        "Evidence and SourceVersion; rel tables SubClassOf, "
        "InstanceOf, HasProperty(sources, confidence), LacksProperty"
        "(sources, confidence), AbnormalFor, AntecedentOf. Writes are "
        "blocked."
    )
)
def query_cypher(cypher: str) -> dict:
    """Args:
        cypher: A read-only Cypher query.
    """
    return tools.query_cypher(cypher)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()

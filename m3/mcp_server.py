"""FastMCP server exposing the Logos KG to AI agents.

Run as:  python -m m3.mcp_server

The server speaks stdio (default MCP transport), so an MCP client like
Claude Code can launch it directly. See README for the client config.

This is a thin wrapper around m3/tools.py -- all the real logic lives
there and is unit-testable without MCP.
"""

from __future__ import annotations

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
        "Run defeasible inference (Clingo over the materialized ASP "
        "program). If `entity` is supplied, returns whether "
        "predicate(entity) is derivable in the stable model along with a "
        "short reason. If `entity` is omitted, returns all entities for "
        "which the predicate holds."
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
        "Run a READ-ONLY Cypher query against the KuzuDB graph. Schema: "
        "node tables Concept(id, label, description), Entity(id, labels, "
        "description), Property(id, label, description), DefeasibleRule"
        "(id, strength, ab_marker, antecedent_concept, consequent_"
        "predicate, description, sources); rel tables SubClassOf, "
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

"""Agent-facing tool implementations.

These are plain Python functions that an AI agent (via MCP) or any
in-process caller can use to explore and reason over the KG. The MCP
server layer is a thin wrapper -- keeping the logic here makes it
testable without spawning a subprocess.

Conventions:
  - All tools return JSON-serializable structures (dicts/lists of
    strings, ints, floats, bools). No Pydantic objects leak out.
  - Identifiers are always KG node_ids (the same IDs used in YAML).
  - Errors are returned as {"error": "..."} dicts rather than raised,
    so the agent gets a useful message instead of a stack trace.

Lazy loading: the KG, KuzuDB connection, and LanceDB table are opened
on first use and cached. The cache is module-level state so the MCP
server reuses connections across tool calls.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import clingo
import kuzu

from .build_lance import open_table
from .embed import embed_texts
from .loader import load_kg
from .schema import KnowledgeGraph


def _project_root() -> Path:
    """Project root = directory above this file's directory."""
    return Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def _kg() -> KnowledgeGraph:
    return load_kg(_project_root())


@lru_cache(maxsize=1)
def _kuzu_conn() -> kuzu.Connection:
    db = kuzu.Database(str(_project_root() / "build" / "kg.kuzu"), read_only=True)
    return kuzu.Connection(db)


@lru_cache(maxsize=1)
def _lance_table():
    return open_table(_project_root() / "build" / "kg.lance")


# ----------------------------------------------------------------------
# Tool: search_kg
# ----------------------------------------------------------------------

def search_kg(
    query: str,
    limit: int = 10,
    node_type: str | None = None,
) -> dict:
    """Semantic search over the KG. Returns nodes nearest to the query.

    Args:
        query: Natural-language description of what you're looking for.
        limit: Max number of hits to return (default 10).
        node_type: Optional filter: "concept" | "entity" | "property".

    Returns:
        {"query": ..., "hits": [{"node_id", "node_type", "text", "distance"}, ...]}
    """
    if node_type and node_type not in ("concept", "entity", "property"):
        return {"error": f"node_type must be one of concept/entity/property, got {node_type!r}"}

    table = _lance_table()
    [vec] = embed_texts([query])
    q = table.search(vec).limit(limit).select(["node_id", "node_type", "text"])
    if node_type:
        q = q.where(f"node_type = '{node_type}'")

    hits = q.to_list()
    # Each hit has a `_distance` field from the search; surface it under
    # a stable name so callers don't depend on Lance internals.
    out = []
    for h in hits:
        out.append(
            {
                "node_id": h["node_id"],
                "node_type": h["node_type"],
                "text": h["text"],
                "distance": float(h.get("_distance", 0.0)),
            }
        )
    return {"query": query, "hits": out}


# ----------------------------------------------------------------------
# Tool: get_node
# ----------------------------------------------------------------------

def get_node(node_id: str) -> dict:
    """Return a full structured view of any KG node by ID.

    Args:
        node_id: The node identifier (e.g. "pingu", "bird", "birds_fly").

    Returns:
        A dict whose shape depends on node_type. Each variant includes
        `node_type` so the caller can branch.
    """
    kg = _kg()

    if node_id in kg.concepts:
        c = kg.concepts[node_id]
        subclasses = sorted(
            cid for cid, x in kg.concepts.items() if node_id in x.subClassOf
        )
        instances = sorted(
            eid for eid, e in kg.entities.items() if e.instanceOf == node_id
        )
        rules_using = sorted(
            rid for rid, r in kg.rules.items() if r.antecedent_concept == node_id
        )
        return {
            "node_type": "concept",
            "id": c.id,
            "label": c.label,
            "description": c.description,
            "subClassOf": c.subClassOf,
            "directSubclasses": subclasses,
            "directInstances": instances,
            "antecedentOfRules": rules_using,
        }

    if node_id in kg.entities:
        e = kg.entities[node_id]
        parents = _ancestors(kg, e.instanceOf)
        return {
            "node_type": "entity",
            "id": e.id,
            "labels": e.labels,
            "description": e.description,
            "instanceOf": e.instanceOf,
            "ancestors": parents,
            "hasProperty": [
                {
                    "property": pa.property,
                    "value": pa.value,
                    "sources": pa.sources,
                    "confidence": pa.confidence,
                }
                for pa in e.hasProperty
            ],
            "lacksProperty": [
                {
                    "property": pa.property,
                    "sources": pa.sources,
                    "confidence": pa.confidence,
                }
                for pa in e.lacksProperty
            ],
            "abnormalFor": e.abnormalFor,
        }

    if node_id in kg.properties:
        p = kg.properties[node_id]
        having = sorted(
            eid
            for eid, e in kg.entities.items()
            if any(pa.property == node_id for pa in e.hasProperty)
        )
        lacking = sorted(
            eid
            for eid, e in kg.entities.items()
            if any(pa.property == node_id for pa in e.lacksProperty)
        )
        return {
            "node_type": "property",
            "id": p.id,
            "label": p.label,
            "description": p.description,
            "entitiesHaving": having,
            "entitiesLacking": lacking,
        }

    if node_id in kg.rules:
        r = kg.rules[node_id]
        exceptions = sorted(
            eid for eid, e in kg.entities.items() if node_id in e.abnormalFor
        )
        return {
            "node_type": "defeasible_rule",
            "id": r.id,
            "strength": r.strength,
            "antecedent_concept": r.antecedent_concept,
            "ab_marker": r.ab_marker,
            "consequent_predicate": r.consequent_predicate,
            "description": r.description,
            "sources": r.sources,
            "knownExceptions": exceptions,
            "asp": (
                f"{r.consequent_predicate}(X) :- "
                f"{r.antecedent_concept}(X), not {r.ab_marker}(X)."
            ),
        }

    return {"error": f"unknown node_id: {node_id!r}"}


def _ancestors(kg: KnowledgeGraph, cid: str) -> list[str]:
    """Return cid and all transitive parents."""
    out: list[str] = []
    seen: set[str] = set()
    stack = [cid]
    while stack:
        cur = stack.pop()
        if cur in seen or cur not in kg.concepts:
            continue
        seen.add(cur)
        out.append(cur)
        stack.extend(kg.concepts[cur].subClassOf)
    return out


# ----------------------------------------------------------------------
# Tool: list_concepts
# ----------------------------------------------------------------------

def list_concepts() -> dict:
    """Return the full concept hierarchy as a parent->children mapping
    plus a list of root concepts (those without a parent)."""
    kg = _kg()
    children: dict[str, list[str]] = {}
    for cid, c in kg.concepts.items():
        for parent in c.subClassOf:
            children.setdefault(parent, []).append(cid)
    roots = sorted(cid for cid, c in kg.concepts.items() if not c.subClassOf)
    return {
        "roots": roots,
        "children": {k: sorted(v) for k, v in children.items()},
        "total": len(kg.concepts),
    }


# ----------------------------------------------------------------------
# Tool: list_rules
# ----------------------------------------------------------------------

def list_rules() -> dict:
    """Return all defeasible rules with their structure and known exceptions."""
    kg = _kg()
    rules = []
    for rid in sorted(kg.rules):
        r = kg.rules[rid]
        exceptions = sorted(
            eid for eid, e in kg.entities.items() if rid in e.abnormalFor
        )
        rules.append(
            {
                "id": r.id,
                "strength": r.strength,
                "antecedent_concept": r.antecedent_concept,
                "consequent_predicate": r.consequent_predicate,
                "ab_marker": r.ab_marker,
                "description": r.description,
                "knownExceptions": exceptions,
            }
        )
    return {"rules": rules, "total": len(rules)}


# ----------------------------------------------------------------------
# Tool: query (defeasible inference via Clingo)
# ----------------------------------------------------------------------

def query(predicate: str, entity: str | None = None) -> dict:
    """Run defeasible inference over the materialized ASP program.

    Args:
        predicate: A predicate name like "can_fly", "live_birth", "bird".
        entity: Optional entity ID. If given, returns whether
            predicate(entity) holds. If omitted, returns all entities for
            which the predicate holds.

    Returns:
        Either {"predicate", "entity", "holds": bool, "reason": str}
        or     {"predicate", "entities": [...]}
    """
    program_path = _project_root() / "build" / "program.lp"
    if not program_path.exists():
        return {"error": f"ASP program not found at {program_path}; run `python -m m3.build`"}

    ctl = clingo.Control(["--warn=none"])
    ctl.load(str(program_path))
    ctl.ground([("base", [])])

    by_pred: dict[str, set[str]] = {}
    with ctl.solve(yield_=True) as handle:
        for model in handle:
            for s in model.symbols(shown=True):
                atom = str(s)
                if "(" in atom:
                    pred, rest = atom.split("(", 1)
                    by_pred.setdefault(pred, set()).add(rest.rstrip(")"))
            break

    matching = sorted(by_pred.get(predicate, set()))

    if entity is None:
        return {"predicate": predicate, "entities": matching}

    holds = entity in by_pred.get(predicate, set())

    # Build an explanation for the agent.
    kg = _kg()
    reason = _explain(kg, by_pred, predicate, entity, holds)
    return {
        "predicate": predicate,
        "entity": entity,
        "holds": holds,
        "reason": reason,
    }


def _explain(
    kg: KnowledgeGraph,
    by_pred: dict[str, set[str]],
    predicate: str,
    entity: str,
    holds: bool,
) -> str:
    """Build a short natural-language explanation for the answer."""
    # Find rules whose consequent matches the predicate.
    matching_rules = [r for r in kg.rules.values() if r.consequent_predicate == predicate]

    if holds:
        # Was the entity derived via a default rule? Identify which.
        for r in matching_rules:
            if entity in by_pred.get(r.antecedent_concept, set()) \
               and entity not in by_pred.get(r.ab_marker, set()):
                return (
                    f"{entity} satisfies the default rule {r.id!r} "
                    f"({r.description}): it is a {r.antecedent_concept} "
                    f"and is NOT marked as an exception ({r.ab_marker})."
                )
        return f"{entity} satisfies {predicate} (no defeasible rule was the source)."

    # holds == False
    for r in matching_rules:
        in_antecedent = entity in by_pred.get(r.antecedent_concept, set())
        is_exception = entity in by_pred.get(r.ab_marker, set())
        if in_antecedent and is_exception:
            return (
                f"{entity} is a {r.antecedent_concept} so the default rule "
                f"{r.id!r} ({r.description}) would normally apply, but {entity} "
                f"is a known exception ({r.ab_marker})."
            )
        if not in_antecedent:
            return (
                f"{entity} is not a {r.antecedent_concept}, so the rule "
                f"{r.id!r} cannot derive {predicate}({entity})."
            )
    if not matching_rules:
        return f"No defeasible rule produces {predicate}; nothing derives it for {entity}."
    return f"{predicate}({entity}) is not derivable in the stable model."


# ----------------------------------------------------------------------
# Tool: query_cypher (advanced / power-user)
# ----------------------------------------------------------------------

def query_cypher(cypher: str) -> dict:
    """Run a read-only Cypher query against the KuzuDB graph index.

    Powerful but raw: the agent must know the schema (Concept, Entity,
    Property, DefeasibleRule nodes; SubClassOf, InstanceOf, HasProperty,
    LacksProperty, AbnormalFor, AntecedentOf relationships).

    Returns:
        {"columns": [...], "rows": [[...], ...]} on success
        {"error": "..."} on failure
    """
    if not cypher.strip():
        return {"error": "empty query"}
    # Light guard: block destructive operations.
    lowered = cypher.lower()
    for forbidden in ("create ", "merge ", "delete ", "set ", "drop "):
        if forbidden in lowered:
            return {"error": f"query is not read-only ({forbidden.strip()!r} detected)"}
    try:
        conn = _kuzu_conn()
        result = conn.execute(cypher)
        cols = list(result.get_column_names())
        rows: list[list] = []
        while result.has_next():
            rows.append(list(result.get_next()))
        return {"columns": cols, "rows": rows}
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}

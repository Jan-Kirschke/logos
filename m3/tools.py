"""Agent-facing KG tools (plain Python, JSON-safe). See DOCS.md 2.2.9.

Errors are returned as {"error": ...} dicts. Connections are lru_cached
so MCP-server calls share state.
"""

from __future__ import annotations

import os
from datetime import datetime
from functools import lru_cache
from pathlib import Path

# Silence LanceDB Rust warnings
os.environ["RUST_LOG"] = "error"

import clingo
import kuzu
from pydantic import TypeAdapter, ValidationError

from .build_lance import open_table
from .embed import embed_texts
from .loader import load_kg
from .query import query_assertions as _query_assertions
from .runtime import published_version
from .schema import (
    AssertionCondition,
    AssertionValue,
    DatePoint,
    KnowledgeGraph,
)
from .symbolic import evaluate_predicate_models

_ASSERTION_VALUE_ADAPTER = TypeAdapter(AssertionValue)


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _runtime_version() -> str | None:
    return published_version(_project_root())


@lru_cache(maxsize=2)
def _kg(version: str | None = None) -> KnowledgeGraph:
    return load_kg(_project_root())


@lru_cache(maxsize=2)
def _kuzu_conn(version: str | None = None) -> kuzu.Connection:
    db = kuzu.Database(str(_project_root() / "build" / "kg.kuzu"), read_only=True)
    return kuzu.Connection(db)


@lru_cache(maxsize=2)
def _lance_table(version: str | None = None):
    return open_table(_project_root() / "build" / "kg.lance")


def _runtime_kg() -> KnowledgeGraph:
    version = _runtime_version()
    try:
        return _kg(version)
    except TypeError as exc:
        # Keep small test doubles and older integrations that expose _kg() working.
        if "positional" not in str(exc) and "argument" not in str(exc):
            raise
        return _kg()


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

    table = _lance_table(_runtime_version())
    [vec] = embed_texts([query])
    q = table.search(vec).limit(limit).select(["node_id", "node_type", "text"])
    if node_type:
        q = q.where(f"node_type = '{node_type}'")

    hits = q.to_list()
    # Lance returns _distance as an implementation detail; expose it as `distance`.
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


def get_node(node_id: str) -> dict:
    """Return a full structured view of any KG node by ID.

    Args:
        node_id: The node identifier (e.g. "pingu", "bird", "birds_fly").

    Returns:
        A dict whose shape depends on node_type. Each variant includes
        `node_type` so the caller can branch.
    """
    kg = _runtime_kg()

    if node_id in kg.concepts:
        c = kg.concepts[node_id]
        subclasses = sorted(
            cid for cid, x in kg.concepts.items() if node_id in x.subClassOf
        )
        instances = sorted(
            eid for eid, e in kg.entities.items() if node_id in e.all_types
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
        parents = list(dict.fromkeys(
            parent for type_id in e.all_types for parent in _ancestors(kg, type_id)
        ))
        from .build_asp import get_assertion_weight
        return {
            "node_type": "entity",
            "id": e.id,
            "labels": e.labels,
            "description": e.description,
            "instanceOf": e.instanceOf,
            "types": e.all_types,
            "ancestors": parents,
            "hasProperty": [
                {
                    "property": pa.property,
                    "value": pa.value,
                    "sources": [pa.source_ref] if hasattr(pa, "source_ref") else pa.sources,
                    "confidence": get_assertion_weight(pa, kg) / 100.0 if hasattr(pa, "source_ref") else pa.confidence,
                }
                for pa in e.hasProperty
            ],
            "lacksProperty": [
                {
                    "property": pa.property,
                    "sources": [pa.source_ref] if hasattr(pa, "source_ref") else pa.sources,
                    "confidence": get_assertion_weight(pa, kg) / 100.0 if hasattr(pa, "source_ref") else pa.confidence,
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


def list_concepts() -> dict:
    """Return the full concept hierarchy as a parent->children mapping
    plus a list of root concepts (those without a parent)."""
    kg = _runtime_kg()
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


def list_rules() -> dict:
    """Return all defeasible rules with their structure and known exceptions."""
    kg = _runtime_kg()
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


def query_assertions(
    subject: str,
    predicate: str,
    *,
    object_value: dict | AssertionValue | None = None,
    conditions: list[dict | AssertionCondition] | None = None,
    known_at: str | datetime | None = None,
    valid_at: dict | DatePoint | None = None,
    context_id: str | None = None,
) -> dict:
    """Run a direct assertion query with explicit scope and evidence provenance."""
    try:
        value = (
            _ASSERTION_VALUE_ADAPTER.validate_python(object_value)
            if object_value is not None
            else None
        )
        parsed_conditions = [
            item if isinstance(item, AssertionCondition) else AssertionCondition.model_validate(item)
            for item in conditions or []
        ]
        if isinstance(known_at, str):
            known_at = datetime.fromisoformat(known_at.replace("Z", "+00:00"))
        date_point = (
            valid_at if isinstance(valid_at, DatePoint) else DatePoint.model_validate(valid_at)
            if valid_at is not None
            else None
        )
        result = _query_assertions(
            _runtime_kg(),
            subject=subject,
            predicate=predicate,
            object=value,
            conditions=parsed_conditions,
            known_at=known_at,
            valid_at=date_point,
            context_id=context_id,
        )
        return result.model_dump(mode="json")
    except (TypeError, ValueError, ValidationError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def query(predicate: str, entity: str | None = None) -> dict:
    """Run defeasible inference over the materialized ASP program.

    Args:
        predicate: A predicate name like "can_fly", "live_birth", "bird".
        entity: Optional entity ID. If given, returns whether
            predicate(entity) holds. If omitted, returns all entities for
            which the predicate holds.

    Returns:
        A focused query returns truth_status, nullable holds, reason and origin.
        A predicate-only query returns only universally supported entities.
    """
    _runtime_version()
    program_path = _project_root() / "build" / "program.lp"
    if not program_path.exists():
        return {"error": f"ASP program not found at {program_path}; run `python -m m3.build`"}

    ctl = clingo.Control(["--warn=none"])
    ctl.configuration.solve.models = 0
    ctl.load(str(program_path))
    ctl.ground([("base", [])])

    models: list[set[str]] = []
    with ctl.solve(yield_=True) as handle:
        models.extend(
            {str(symbol) for symbol in model.symbols(shown=True)} for model in handle
        )

    common_atoms = set.intersection(*models) if models else set()
    by_pred: dict[str, set[str]] = {}
    for atom in common_atoms:
        if "(" in atom and not atom.startswith("-"):
            pred, rest = atom.split("(", 1)
            by_pred.setdefault(pred, set()).add(rest.rstrip(")"))
    matching = sorted(by_pred.get(predicate, set()))

    if entity is None:
        return {"predicate": predicate, "entities": matching}

    evaluation = evaluate_predicate_models(models, predicate, entity)
    kg = _runtime_kg()
    reason = evaluation.reason
    if evaluation.truth_status == "confirmed":
        reason = _explain(kg, by_pred, predicate, entity, True)
    origin = _symbolic_origin(kg, common_atoms, predicate, entity)
    return {
        "predicate": predicate,
        "entity": entity,
        "holds": evaluation.holds,
        "truth_status": evaluation.truth_status,
        "model_statuses": evaluation.model_statuses,
        "reason": reason,
        "origin": origin,
    }


def _symbolic_origin(
    kg: KnowledgeGraph, atoms: set[str], predicate: str, entity: str
) -> dict:
    """Resolve ASP support IDs into their canonical evidence and derivation refs."""
    assertion_ids: set[str] = set()
    legacy_support_ids: set[str] = set()
    rule_ids: set[str] = set()

    for atom in atoms:
        try:
            symbol = clingo.parse_term(atom)
        except RuntimeError:
            continue
        if symbol.type != clingo.SymbolType.Function:
            continue
        args = symbol.arguments
        if (
            symbol.name in {"positive_support", "negative_support"}
            and len(args) == 3
            and str(args[0]) == predicate
            and str(args[1]) == entity
        ):
            support_id = str(args[2])
            if support_id.startswith("assertion_"):
                assertion_ids.add(support_id)
            else:
                legacy_support_ids.add(support_id)
        elif (
            symbol.name == "rule_application"
            and len(args) == 2
            and str(args[1]) == entity
        ):
            rule_ids.add(str(args[0]))

    assertions = {item.id: item for item in kg.assertions if item.id in assertion_ids}
    evidence_ids = {
        evidence_id for assertion in assertions.values() for evidence_id in assertion.evidence_ids
    }
    premise_ids = {
        premise_id for assertion in assertions.values() for premise_id in assertion.premise_ids
    }
    rule_ids.update(rule_id for assertion in assertions.values() for rule_id in assertion.rule_ids)
    evidence_by_id = {item.id: item for item in kg.evidence}
    evidence = [evidence_by_id[item] for item in sorted(evidence_ids) if item in evidence_by_id]
    source_version_ids = {item.source_version_id for item in evidence}
    versions_by_id = {item.id: item for item in kg.source_versions}
    source_versions = [
        versions_by_id[item] for item in sorted(source_version_ids) if item in versions_by_id
    ]
    return {
        "assertion_ids": sorted(assertion_ids),
        "legacy_support_ids": sorted(legacy_support_ids),
        "evidence": [item.model_dump(mode="json") for item in evidence],
        "source_versions": [item.model_dump(mode="json") for item in source_versions],
        "premise_ids": sorted(premise_ids),
        "rule_ids": sorted(rule_ids),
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
        conn = _kuzu_conn(_runtime_version())
        result = conn.execute(cypher)
        cols = list(result.get_column_names())
        rows: list[list] = []
        while result.has_next():
            rows.append(list(result.get_next()))
        return {"columns": cols, "rows": rows}
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def ask_with_context(
    question: str,
    known_at: str | None = None,
    valid_at: dict | None = None,
    location: str | None = None,
) -> dict:
    """Answer a supported question, persist a Context Workspace snapshot, and return references."""
    if not isinstance(question, str) or not question.strip():
        return {
            "ok": False,
            "status": "parse_error",
            "question": question if isinstance(question, str) else "",
            "error": "question must be a non-empty string",
            "truth_status": None,
            "holds": None,
            "answer": None,
            "context_id": None,
            "fingerprint": None,
            "workspace_summary": None,
            "clarification": None,
        }

    from orchestrator import pipeline

    try:
        result = pipeline.ask_with_context(
            question,
            run_lnn=False,
            known_at=known_at,
            valid_at=valid_at,
            location=location,
        )
    except (RuntimeError, ValueError, TypeError) as exc:
        return {
            "ok": False,
            "status": "query_error",
            "question": question,
            "error": f"{type(exc).__name__}: {exc}",
            "truth_status": None,
            "holds": None,
            "answer": None,
            "context_id": None,
            "fingerprint": None,
            "workspace_summary": None,
            "clarification": None,
        }

    verdict = result.answer.verdict
    answer_payload = {
        "truth_status": verdict.truth_status,
        "holds": verdict.holds,
        "flag": verdict.flag,
        "reason": verdict.clingo_reason,
        "human_answer": verdict.human_answer,
        "entity_id": result.answer.parsed_entity,
        "predicate_id": result.answer.parsed_predicate,
    }
    if not result.ok or result.workspace is None or result.fingerprint is None:
        return {
            "ok": False,
            "status": result.status,
            "question": result.question,
            "error": result.error or "could not create context workspace",
            "truth_status": verdict.truth_status,
            "holds": verdict.holds,
            "answer": answer_payload,
            "context_id": None,
            "fingerprint": None,
            "workspace_summary": None,
            "clarification": result.clarification,
        }

    workspace = result.workspace
    return {
        "ok": True,
        "status": "ok",
        "question": result.question,
        "truth_status": verdict.truth_status,
        "holds": verdict.holds,
        "reason": verdict.clingo_reason,
        "human_answer": verdict.human_answer,
        "answer": answer_payload,
        "context_id": result.context_id,
        "fingerprint": result.fingerprint,
        "workspace_summary": {
            "context_id": workspace.id,
            "fingerprint": result.fingerprint,
            "kg_version": workspace.kg_version,
            "workspace_status": workspace.status,
            "analysis_status": workspace.analysis_status,
            "scope": workspace.scope.model_dump(mode="json"),
            "entity_ids": list(workspace.entity_ids),
            "premise_count": len(workspace.premises),
            "evidence_count": len(workspace.evidence),
            "open_gap_count": len(workspace.gaps),
            "premises": [
                {
                    "id": item.id,
                    "statement": item.statement,
                    "kind": item.kind,
                    "status": item.status,
                }
                for item in workspace.premises
            ],
            "open_gaps": [
                {
                    "id": item.id,
                    "reason": item.reason,
                    "description": item.description,
                }
                for item in workspace.gaps
            ],
        },
    }

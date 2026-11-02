"""Deterministic structural walks over KuzuDB -> ordered node_id sequence. DOCS.md 2.4.1."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import kuzu


@dataclass(frozen=True)
class WalkConfig:
    """Knobs for the walk policy."""

    taxonomy_depth: int = 3
    include_siblings: bool = True
    sibling_cap: int = 3
    include_properties: bool = True
    include_rules: bool = True
    max_length: int = 16


_DEFAULT_WALK_CONFIG = WalkConfig()


def _has_assertion_table(conn: kuzu.Connection) -> bool:
    rows = conn.execute("CALL show_tables() RETURN name")
    while rows.has_next():
        if rows.get_next()[0] == "Assertion":
            return True
    return False


def walk_for_entity(
    conn: kuzu.Connection,
    entity_id: str,
    config: WalkConfig = _DEFAULT_WALK_CONFIG,
    *,
    _assertions_materialized: bool | None = None,
) -> list[str]:
    """Return a deterministic typed-neighborhood walk for an entity."""
    nodes: list[str] = [entity_id]

    rows = conn.execute(
        """
        MATCH (e:Entity {id: $eid})-[:InstanceOf]->(c:Concept)
        RETURN c.id
        """,
        {"eid": entity_id},
    )
    direct_classes: set[str] = set()
    while rows.has_next():
        direct_classes.add(rows.get_next()[0])
    direct_types = sorted(direct_classes)
    nodes.extend(direct_types)

    if config.taxonomy_depth > 0:
        ancestors: set[str] = set()
        for direct_class in direct_types:
            ancestors_q = conn.execute(
                f"""
                MATCH (c:Concept {{id: $cid}})-[:SubClassOf*1..{config.taxonomy_depth}]->(p:Concept)
                RETURN DISTINCT p.id
                """,
                {"cid": direct_class},
            )
            while ancestors_q.has_next():
                ancestors.add(ancestors_q.get_next()[0])
        nodes.extend(sorted(ancestors))

    if config.include_siblings and direct_types:
        siblings: set[str] = set()
        for direct_class in direct_types:
            siblings_q = conn.execute(
                """
                MATCH (s:Entity)-[:InstanceOf]->(:Concept {id: $cid})
                WHERE s.id <> $eid
                RETURN s.id
                """,
                {"cid": direct_class, "eid": entity_id},
            )
            while siblings_q.has_next():
                siblings.add(siblings_q.get_next()[0])
        nodes.extend(sorted(siblings)[: config.sibling_cap])

    if config.include_properties:
        for rel in ("HasProperty", "LacksProperty"):
            props_q = conn.execute(
                f"""
                MATCH (:Entity {{id: $eid}})-[:{rel}]->(p:Property)
                RETURN p.id
                """,
                {"eid": entity_id},
            )
            props: list[str] = []
            while props_q.has_next():
                props.append(props_q.get_next()[0])
            nodes.extend(sorted(props))

        if _assertions_materialized is None:
            _assertions_materialized = _has_assertion_table(conn)
        if _assertions_materialized:
            assertions_q = conn.execute(
                """
                MATCH (a:Assertion {subject_id: $eid})
                RETURN a.predicate_id, a.object_entity_id, a.conditions
                """,
                {"eid": entity_id},
            )
            assertions: list[tuple[str, str, list[str]]] = []
            while assertions_q.has_next():
                predicate, object_entity, conditions_json = assertions_q.get_next()
                condition_ids = [item["key"] for item in json.loads(conditions_json)]
                assertions.append((predicate, object_entity, condition_ids))
            for predicate, object_entity, condition_ids in sorted(assertions):
                nodes.append(predicate)
                nodes.extend(condition_ids)
                if object_entity:
                    nodes.append(object_entity)

    if config.include_rules:
        rules_q = conn.execute(
            """
            MATCH (:Entity {id: $eid})-[:AbnormalFor]->(r:DefeasibleRule)
            RETURN r.id
            """,
            {"eid": entity_id},
        )
        rules: list[str] = []
        while rules_q.has_next():
            rules.append(rules_q.get_next()[0])
        nodes.extend(sorted(rules))

    seen: set[str] = set()
    out: list[str] = []
    for node in nodes:
        if node in seen:
            continue
        seen.add(node)
        out.append(node)
        if len(out) >= config.max_length:
            break
    return out


def walks_for_entities(
    db_path: Path,
    entity_ids: list[str],
    config: WalkConfig = _DEFAULT_WALK_CONFIG,
) -> dict[str, list[str]]:
    """Convenience: compute walks for many entities sharing one connection."""
    db = kuzu.Database(str(db_path), read_only=True)
    conn = kuzu.Connection(db)
    assertions_materialized = _has_assertion_table(conn)
    res = {
        eid: walk_for_entity(
            conn, eid, config, _assertions_materialized=assertions_materialized
        )
        for eid in entity_ids
    }
    del conn
    del db
    return res

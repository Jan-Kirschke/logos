"""Random / deterministic walks over the KuzuDB graph.

For each entity, we produce an ordered sequence of node_ids that
encodes its structural context. The sequence is what gets fed to the
LTC cell, with each node_id resolved to its embedding via LanceDB.

For V1 we use a deterministic walk: BFS up the taxonomy + neighborhood
properties + rule annotations. This makes the training data
reproducible and easy to debug. Stochastic walks become useful when
the KG is large enough that exhaustive context exceeds the context
window.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import kuzu


@dataclass(frozen=True)
class WalkConfig:
    """Knobs for the walk policy."""

    taxonomy_depth: int = 3        # how many SubClassOf hops up from the entity's class
    include_siblings: bool = True  # include other entities of the same class (up to sibling_cap)
    sibling_cap: int = 3
    include_properties: bool = True
    include_rules: bool = True
    max_length: int = 16           # safety cap on sequence length


def walk_for_entity(
    conn: kuzu.Connection,
    entity_id: str,
    config: WalkConfig = WalkConfig(),
) -> list[str]:
    """Return an ordered list of node_ids that describe the entity's KG context.

    The first element is always the entity itself. Subsequent elements
    are added in deterministic order (taxonomy ancestors, then
    properties, then sibling instances, then rules the entity is
    abnormal for).
    """
    nodes: list[str] = [entity_id]

    # 1. The entity's direct class
    rows = conn.execute(
        """
        MATCH (e:Entity {id: $eid})-[:InstanceOf]->(c:Concept)
        RETURN c.id
        """,
        {"eid": entity_id},
    )
    direct_class: str | None = None
    while rows.has_next():
        direct_class = rows.get_next()[0]
    if direct_class:
        nodes.append(direct_class)

        # 2. Taxonomy ancestors via SubClassOf*
        if config.taxonomy_depth > 0:
            ancestors_q = conn.execute(
                f"""
                MATCH (c:Concept {{id: $cid}})-[:SubClassOf*1..{config.taxonomy_depth}]->(p:Concept)
                RETURN DISTINCT p.id
                """,
                {"cid": direct_class},
            )
            ancestors: list[str] = []
            while ancestors_q.has_next():
                ancestors.append(ancestors_q.get_next()[0])
            ancestors.sort()
            nodes.extend(ancestors)

        # 3. Sibling instances (other entities of the same direct class)
        if config.include_siblings:
            siblings_q = conn.execute(
                """
                MATCH (s:Entity)-[:InstanceOf]->(:Concept {id: $cid})
                WHERE s.id <> $eid
                RETURN s.id
                """,
                {"cid": direct_class, "eid": entity_id},
            )
            siblings: list[str] = []
            while siblings_q.has_next():
                siblings.append(siblings_q.get_next()[0])
            siblings.sort()
            nodes.extend(siblings[: config.sibling_cap])

    # 4. Properties the entity has / lacks (from KuzuDB)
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
            props.sort()
            nodes.extend(props)

    # 5. Rules this entity is abnormal for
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
        rules.sort()
        nodes.extend(rules)

    # 6. Dedupe while preserving order, cap at max_length
    seen: set[str] = set()
    out: list[str] = []
    for n in nodes:
        if n in seen:
            continue
        seen.add(n)
        out.append(n)
        if len(out) >= config.max_length:
            break
    return out


def walks_for_entities(
    db_path: Path,
    entity_ids: list[str],
    config: WalkConfig = WalkConfig(),
) -> dict[str, list[str]]:
    """Convenience: compute walks for many entities sharing one connection."""
    db = kuzu.Database(str(db_path), read_only=True)
    conn = kuzu.Connection(db)
    return {eid: walk_for_entity(conn, eid, config) for eid in entity_ids}

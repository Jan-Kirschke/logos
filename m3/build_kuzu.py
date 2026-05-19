"""Materialize a KnowledgeGraph into a KuzuDB instance.

The DB is a runtime *index*, not source of truth. It's rebuilt from
YAML files via this module. Schema:

  Nodes:
    Concept(id PK, label, description)
    Property(id PK, label, description)
    Entity(id PK, labels[], description)
    DefeasibleRule(id PK, strength, ab_marker, antecedent_concept,
                   consequent_predicate, description)

  Relationships:
    SubClassOf      :: Concept -> Concept
    InstanceOf      :: Entity -> Concept
    HasProperty     :: Entity -> Property (sources[], confidence)
    LacksProperty   :: Entity -> Property (sources[], confidence)
    AbnormalFor     :: Entity -> DefeasibleRule
    AntecedentOf    :: Concept -> DefeasibleRule  (denormalized for fast lookup)
"""

from __future__ import annotations

import shutil
from pathlib import Path

import kuzu

from .schema import KnowledgeGraph


def materialize_kuzu(kg: KnowledgeGraph, db_path: Path) -> kuzu.Database:
    """Build a fresh KuzuDB at db_path. Existing DB at the path is removed.

    KuzuDB stores either as a single file or a directory depending on
    version. Plus it writes sidecar files (e.g. .wal). Handle both layouts
    and clean up sidecars.
    """
    if db_path.exists():
        if db_path.is_dir():
            shutil.rmtree(db_path)
        else:
            db_path.unlink()
    # Clean up sidecar files (.wal, .shadow, etc.)
    for sidecar in db_path.parent.glob(db_path.name + ".*"):
        if sidecar.is_file():
            sidecar.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    db = kuzu.Database(str(db_path))
    conn = kuzu.Connection(db)

    # ---- Schema ----
    conn.execute(
        """
        CREATE NODE TABLE Concept(
            id STRING,
            label STRING,
            description STRING,
            PRIMARY KEY(id)
        )
        """
    )
    conn.execute(
        """
        CREATE NODE TABLE Property(
            id STRING,
            label STRING,
            description STRING,
            PRIMARY KEY(id)
        )
        """
    )
    conn.execute(
        """
        CREATE NODE TABLE Entity(
            id STRING,
            labels STRING[],
            description STRING,
            PRIMARY KEY(id)
        )
        """
    )
    conn.execute(
        """
        CREATE NODE TABLE DefeasibleRule(
            id STRING,
            strength STRING,
            ab_marker STRING,
            antecedent_concept STRING,
            consequent_predicate STRING,
            description STRING,
            sources STRING[],
            PRIMARY KEY(id)
        )
        """
    )

    conn.execute("CREATE REL TABLE SubClassOf(FROM Concept TO Concept)")
    conn.execute("CREATE REL TABLE InstanceOf(FROM Entity TO Concept)")
    conn.execute(
        """
        CREATE REL TABLE HasProperty(
            FROM Entity TO Property,
            sources STRING[],
            confidence DOUBLE
        )
        """
    )
    conn.execute(
        """
        CREATE REL TABLE LacksProperty(
            FROM Entity TO Property,
            sources STRING[],
            confidence DOUBLE
        )
        """
    )
    conn.execute("CREATE REL TABLE AbnormalFor(FROM Entity TO DefeasibleRule)")
    conn.execute("CREATE REL TABLE AntecedentOf(FROM Concept TO DefeasibleRule)")

    # ---- Nodes ----
    for c in kg.concepts.values():
        conn.execute(
            "CREATE (:Concept {id: $id, label: $label, description: $description})",
            {"id": c.id, "label": c.label, "description": c.description or ""},
        )

    for p in kg.properties.values():
        conn.execute(
            "CREATE (:Property {id: $id, label: $label, description: $description})",
            {"id": p.id, "label": p.label, "description": p.description or ""},
        )

    for e in kg.entities.values():
        conn.execute(
            "CREATE (:Entity {id: $id, labels: $labels, description: $description})",
            {"id": e.id, "labels": e.labels, "description": e.description or ""},
        )

    for r in kg.rules.values():
        conn.execute(
            """
            CREATE (:DefeasibleRule {
                id: $id,
                strength: $strength,
                ab_marker: $ab_marker,
                antecedent_concept: $antecedent_concept,
                consequent_predicate: $consequent_predicate,
                description: $description,
                sources: $sources
            })
            """,
            {
                "id": r.id,
                "strength": r.strength,
                "ab_marker": r.ab_marker,
                "antecedent_concept": r.antecedent_concept,
                "consequent_predicate": r.consequent_predicate,
                "description": r.description or "",
                "sources": r.sources,
            },
        )

    # ---- Relationships ----
    for c in kg.concepts.values():
        for parent in c.subClassOf:
            conn.execute(
                """
                MATCH (child:Concept {id: $child}), (parent:Concept {id: $parent})
                CREATE (child)-[:SubClassOf]->(parent)
                """,
                {"child": c.id, "parent": parent},
            )

    for e in kg.entities.values():
        conn.execute(
            """
            MATCH (e:Entity {id: $eid}), (c:Concept {id: $cid})
            CREATE (e)-[:InstanceOf]->(c)
            """,
            {"eid": e.id, "cid": e.instanceOf},
        )

        for pa in e.hasProperty:
            conn.execute(
                """
                MATCH (e:Entity {id: $eid}), (p:Property {id: $pid})
                CREATE (e)-[:HasProperty {sources: $sources, confidence: $confidence}]->(p)
                """,
                {
                    "eid": e.id,
                    "pid": pa.property,
                    "sources": pa.sources,
                    "confidence": pa.confidence,
                },
            )
        for pa in e.lacksProperty:
            conn.execute(
                """
                MATCH (e:Entity {id: $eid}), (p:Property {id: $pid})
                CREATE (e)-[:LacksProperty {sources: $sources, confidence: $confidence}]->(p)
                """,
                {
                    "eid": e.id,
                    "pid": pa.property,
                    "sources": pa.sources,
                    "confidence": pa.confidence,
                },
            )

        for rule_id in e.abnormalFor:
            conn.execute(
                """
                MATCH (e:Entity {id: $eid}), (r:DefeasibleRule {id: $rid})
                CREATE (e)-[:AbnormalFor]->(r)
                """,
                {"eid": e.id, "rid": rule_id},
            )

    for r in kg.rules.values():
        conn.execute(
            """
            MATCH (c:Concept {id: $cid}), (r:DefeasibleRule {id: $rid})
            CREATE (c)-[:AntecedentOf]->(r)
            """,
            {"cid": r.antecedent_concept, "rid": r.id},
        )

    return db

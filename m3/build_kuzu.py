"""KnowledgeGraph -> KuzuDB. Embedded, read-only after build. See DOCS.md 2.2.5."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import kuzu

from .schema import KnowledgeGraph


def materialize_kuzu(kg: KnowledgeGraph, db_path: Path) -> kuzu.Database:
    """Build a fresh KuzuDB at db_path. Existing DB and its sidecars are removed."""
    # KuzuDB stores as file or directory depending on version, plus .wal sidecars.
    if db_path.exists():
        if db_path.is_dir():
            shutil.rmtree(db_path)
        else:
            db_path.unlink()
    for sidecar in db_path.parent.glob(db_path.name + ".*"):
        if sidecar.is_file():
            sidecar.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    db = kuzu.Database(str(db_path))
    conn = kuzu.Connection(db)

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

    conn.execute(
        """
        CREATE NODE TABLE SourceVersion(
            id STRING,
            source_id STRING,
            version STRING,
            snapshot STRING,
            content_hash STRING,
            PRIMARY KEY(id)
        )
        """
    )
    conn.execute(
        """
        CREATE NODE TABLE Evidence(
            id STRING,
            source_version_id STRING,
            independence_key STRING,
            record STRING,
            PRIMARY KEY(id)
        )
        """
    )
    conn.execute(
        """
        CREATE NODE TABLE AssertionRevision(
            id STRING,
            assertion_id STRING,
            recorded_at STRING,
            decision STRING,
            reason STRING,
            evidence_ids STRING[],
            supersedes STRING[],
            retracts STRING[],
            PRIMARY KEY(id)
        )
        """
    )
    conn.execute(
        """
        CREATE NODE TABLE Assertion(
            id STRING,
            subject_id STRING,
            predicate_id STRING,
            object_type STRING,
            object_json STRING,
            object_entity_id STRING,
            polarity STRING,
            conditions STRING,
            validity STRING,
            evidence_ids STRING[],
            premise_ids STRING[],
            rule_ids STRING[],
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

    for c in kg.concepts.values():
        for parent in c.subClassOf:
            conn.execute(
                """
                MATCH (child:Concept {id: $child}), (parent:Concept {id: $parent})
                CREATE (child)-[:SubClassOf]->(parent)
                """,
                {"child": c.id, "parent": parent},
            )

    emitted_property_edges: set[tuple[str, str, str]] = set()
    for e in kg.entities.values():
        for type_id in e.all_types:
            conn.execute(
                """
                MATCH (e:Entity {id: $eid}), (c:Concept {id: $cid})
                CREATE (e)-[:InstanceOf]->(c)
                """,
                {"eid": e.id, "cid": type_id},
            )

        from .build_asp import get_assertion_weight

        for pa in e.hasProperty:
            sources = [pa.source_ref] if hasattr(pa, "source_ref") else pa.sources
            confidence = get_assertion_weight(pa, kg) / 100.0 if hasattr(pa, "source_ref") else pa.confidence
            emitted_property_edges.add((e.id, pa.property, "HasProperty"))
            conn.execute(
                """
                MATCH (e:Entity {id: $eid}), (p:Property {id: $pid})
                CREATE (e)-[:HasProperty {sources: $sources, confidence: $confidence}]->(p)
                """,
                {
                    "eid": e.id,
                    "pid": pa.property,
                    "sources": sources,
                    "confidence": confidence,
                },
            )
        for pa in e.lacksProperty:
            sources = [pa.source_ref] if hasattr(pa, "source_ref") else pa.sources
            confidence = get_assertion_weight(pa, kg) / 100.0 if hasattr(pa, "source_ref") else pa.confidence
            emitted_property_edges.add((e.id, pa.property, "LacksProperty"))
            conn.execute(
                """
                MATCH (e:Entity {id: $eid}), (p:Property {id: $pid})
                CREATE (e)-[:LacksProperty {sources: $sources, confidence: $confidence}]->(p)
                """,
                {
                    "eid": e.id,
                    "pid": pa.property,
                    "sources": sources,
                    "confidence": confidence,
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

    evidence_by_id = {ev.id: ev for ev in kg.evidence}
    source_version_by_id = {sv.id: sv for sv in kg.source_versions}
    for assertion in kg.assertions_as_known_at():
        if (
            assertion.object.kind != "boolean"
            or assertion.conditions
            or assertion.validity.kind not in {"unspecified", "timeless"}
            or assertion.predicate not in kg.properties
            or assertion.subject not in kg.entities
        ):
            continue
        positive = assertion.object.value == (assertion.polarity == "positive")
        rel_name = "HasProperty" if positive else "LacksProperty"
        edge_key = (assertion.subject, assertion.predicate, rel_name)
        if edge_key in emitted_property_edges:
            continue
        emitted_property_edges.add(edge_key)
        sources = sorted(
            {
                source_version_by_id[ev.source_version_id].source.id
                if ev.source_version_id in source_version_by_id
                else ev.source_version_id
                for eid in assertion.evidence_ids
                if (ev := evidence_by_id.get(eid)) is not None
            }
        )
        conn.execute(
            f"""
            MATCH (e:Entity {{id: $eid}}), (p:Property {{id: $pid}})
            CREATE (e)-[:{rel_name} {{sources: $sources, confidence: $confidence}}]->(p)
            """,
            {
                "eid": assertion.subject,
                "pid": assertion.predicate,
                "sources": sources,
                "confidence": 1.0,
            },
        )

    for version in kg.source_versions:
        conn.execute(
            """
            CREATE (:SourceVersion {
                id: $id,
                source_id: $source_id,
                version: $version,
                snapshot: $snapshot,
                content_hash: $content_hash
            })
            """,
            {
                "id": version.id,
                "source_id": version.source.id,
                "version": version.source.version,
                "snapshot": json.dumps(
                    version.source.model_dump(mode="json"),
                    sort_keys=True,
                    ensure_ascii=False,
                ),
                "content_hash": version.content_hash or "",
            },
        )

    for evidence in kg.evidence:
        conn.execute(
            """
            CREATE (:Evidence {
                id: $id,
                source_version_id: $source_version_id,
                independence_key: $independence_key,
                record: $record
            })
            """,
            {
                "id": evidence.id,
                "source_version_id": evidence.source_version_id,
                "independence_key": evidence.independence_key,
                "record": json.dumps(
                    evidence.model_dump(mode="json"),
                    sort_keys=True,
                    ensure_ascii=False,
                ),
            },
        )

    for assertion in kg.assertions:
        object_value = assertion.object.model_dump(mode="json")
        object_entity_id = (
            assertion.object.entity_id
            if hasattr(assertion.object, "entity_id")
            else ""
        )
        conn.execute(
            """
            CREATE (:Assertion {
                id: $id,
                subject_id: $subject_id,
                predicate_id: $predicate_id,
                object_type: $object_type,
                object_json: $object_json,
                object_entity_id: $object_entity_id,
                polarity: $polarity,
                conditions: $conditions,
                validity: $validity,
                evidence_ids: $evidence_ids,
                premise_ids: $premise_ids,
                rule_ids: $rule_ids
            })
            """,
            {
                "id": assertion.id,
                "subject_id": assertion.subject,
                "predicate_id": assertion.predicate,
                "object_type": assertion.object.kind,
                "object_json": json.dumps(object_value, sort_keys=True, ensure_ascii=False),
                "object_entity_id": object_entity_id,
                "polarity": assertion.polarity,
                "conditions": json.dumps(
                    [item.model_dump(mode="json") for item in assertion.conditions],
                    sort_keys=True,
                    ensure_ascii=False,
                ),
                "validity": json.dumps(
                    assertion.validity.model_dump(mode="json"),
                    sort_keys=True,
                    ensure_ascii=False,
                ),
                "evidence_ids": assertion.evidence_ids,
                "premise_ids": assertion.premise_ids,
                "rule_ids": assertion.rule_ids,
            },
        )

    for revision in kg.revisions:
        conn.execute(
            """
            CREATE (:AssertionRevision {
                id: $id,
                assertion_id: $assertion_id,
                recorded_at: $recorded_at,
                decision: $decision,
                reason: $reason,
                evidence_ids: $evidence_ids,
                supersedes: $supersedes,
                retracts: $retracts
            })
            """,
            {
                "id": revision.id,
                "assertion_id": revision.assertion_id,
                "recorded_at": revision.recorded_at.isoformat(),
                "decision": revision.decision,
                "reason": revision.reason,
                "evidence_ids": revision.evidence_ids,
                "supersedes": revision.supersedes,
                "retracts": revision.retracts,
            },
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

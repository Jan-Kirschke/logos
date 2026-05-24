"""Load YAML source files into a validated KnowledgeGraph. See DOCS.md 2.2.3."""

from __future__ import annotations

from pathlib import Path

import yaml

from .schema import (
    Concept,
    DefeasibleRule,
    Entity,
    KnowledgeGraph,
    Property,
    Source,
)


def _load_yaml_list(path: Path) -> list[dict]:
    """Load a YAML file expected to contain a top-level list of dicts."""
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or []
    if not isinstance(data, list):
        raise ValueError(
            f"{path}: expected a top-level YAML list, got {type(data).__name__}"
        )
    return data


def load_kg(project_root: Path) -> KnowledgeGraph:
    """Load the entire KG from the project's YAML source files.

    Layout (relative to project_root):
        ontology/concepts.yaml
        ontology/properties.yaml
        rules/defeasible.yaml
        facts/*.yaml
    """
    concepts: dict[str, Concept] = {}
    for raw in _load_yaml_list(project_root / "ontology" / "concepts.yaml"):
        c = Concept.model_validate(raw)
        if c.id in concepts:
            raise ValueError(f"Duplicate concept id: {c.id!r}")
        concepts[c.id] = c

    properties: dict[str, Property] = {}
    for raw in _load_yaml_list(project_root / "ontology" / "properties.yaml"):
        p = Property.model_validate(raw)
        if p.id in properties:
            raise ValueError(f"Duplicate property id: {p.id!r}")
        properties[p.id] = p

    sources: dict[str, Source] = {}
    sources_file = project_root / "ontology" / "sources.yaml"
    if sources_file.exists():
        for raw in _load_yaml_list(sources_file):
            s = Source.model_validate(raw)
            if s.id in sources:
                raise ValueError(f"Duplicate source id: {s.id!r}")
            sources[s.id] = s

    rules: dict[str, DefeasibleRule] = {}
    for raw in _load_yaml_list(project_root / "rules" / "defeasible.yaml"):
        r = DefeasibleRule.model_validate(raw)
        if r.id in rules:
            raise ValueError(f"Duplicate rule id: {r.id!r}")
        rules[r.id] = r

    entities: dict[str, Entity] = {}
    facts_dir = project_root / "facts"
    if facts_dir.exists():
        for fact_file in sorted(facts_dir.glob("*.yaml")):
            for raw in _load_yaml_list(fact_file):
                e = Entity.model_validate(raw)
                if e.id in entities:
                    raise ValueError(
                        f"Duplicate entity id: {e.id!r} (in {fact_file.name})"
                    )
                entities[e.id] = e

    kg = KnowledgeGraph(
        concepts=concepts,
        properties=properties,
        entities=entities,
        rules=rules,
        sources=sources,
    )

    errors = kg.validate_references()
    if errors:
        raise ValueError("KG cross-reference errors:\n" + "\n".join(f"  - {e}" for e in errors))

    return kg

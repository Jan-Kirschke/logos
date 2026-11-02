"""Load YAML source files into a validated KnowledgeGraph. See DOCS.md 2.2.3."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

import yaml

from .schema import (
    Assertion,
    AssertionRevision,
    Concept,
    DefeasibleRule,
    Entity,
    EvidenceReference,
    KnowledgeGraph,
    Property,
    Source,
    SourceVersion,
)

_T = TypeVar("_T")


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


def _ingest(
    path: Path,
    model: Callable[..., _T],
    target: dict[str, _T],
    *,
    kind: str,
) -> None:
    """Validate every record in ``path`` and merge into ``target`` keyed by id.

    Duplicate ids across files are a hard error -- the KG has a single
    namespace per node type, whether a record comes from ``ontology/`` or
    from a ``datasets/<domain>/`` bundle.
    """
    for raw in _load_yaml_list(path):
        if kind == "entity":
            raw = _normalize_entity_types(raw, path)
        obj = model.model_validate(raw)  # type: ignore[attr-defined]
        if obj.id in target:  # type: ignore[attr-defined]
            if kind == "source version" and target[obj.id] == obj:  # type: ignore[attr-defined]
                continue
            raise ValueError(f"Duplicate {kind} id: {obj.id!r} (in {path.name})")  # type: ignore[attr-defined]
        target[obj.id] = obj  # type: ignore[attr-defined]


def _normalize_entity_types(raw: dict, path: Path) -> dict:
    """Accept legacy single types and normalize all entity types to a list."""
    if not isinstance(raw, dict):
        return raw
    entity = dict(raw)
    primary = entity.get("instanceOf")
    if isinstance(primary, str):
        declared = [primary]
    elif isinstance(primary, list):
        declared = primary
    else:
        return entity

    extra = entity.get("types", [])
    if not isinstance(extra, list):
        return entity
    if not all(isinstance(value, str) for value in (*declared, *extra)):
        return entity
    for values in (declared, extra):
        if len(values) != len(set(values)):
            raise ValueError(
                f"{path}: Entity {entity.get('id')!r} has duplicate type references"
            )
    normalized = list(dict.fromkeys((*declared, *extra)))
    if not normalized:
        return entity
    entity["instanceOf"] = normalized[0]
    entity["types"] = normalized
    return entity


# Filename (stem) -> (model, target-attribute, human label). Used for the
# datasets/<domain>/<type>.yaml convention so each domain bundle stays
# self-contained and typed by filename. See DOCS.md 2.2.11.
_DATASET_TYPES: dict[str, tuple[type, str, str]] = {
    "concepts": (Concept, "concepts", "concept"),
    "properties": (Property, "properties", "property"),
    "sources": (Source, "sources", "source"),
    "rules": (DefeasibleRule, "rules", "rule"),
    "entities": (Entity, "entities", "entity"),
    "assertions": (Assertion, "assertions", "assertion"),
    "revisions": (AssertionRevision, "revisions", "revision"),
    "source_versions": (SourceVersion, "source_versions", "source version"),
    "evidence": (EvidenceReference, "evidence", "evidence"),
}


def load_kg(project_root: Path) -> KnowledgeGraph:
    """Load the entire KG from the project's YAML source files.

    Core layout (relative to project_root):
        ontology/concepts.yaml
        ontology/properties.yaml
        ontology/sources.yaml
        rules/defeasible.yaml
        facts/*.yaml

    Domain bundles (optional, additive):
        datasets/<domain>/concepts.yaml
        datasets/<domain>/properties.yaml
        datasets/<domain>/rules.yaml
        datasets/<domain>/entities.yaml
        datasets/<domain>/sources.yaml

    Every ``datasets/<domain>/`` subdirectory is scanned; files are typed by
    their stem (see ``_DATASET_TYPES``). Ids share one namespace per node
    type across the core files and all domain bundles, so a collision is a
    hard error regardless of which file it came from.
    """
    concepts: dict[str, Concept] = {}
    properties: dict[str, Property] = {}
    sources: dict[str, Source] = {}
    rules: dict[str, DefeasibleRule] = {}
    entities: dict[str, Entity] = {}
    assertions: dict[str, Assertion] = {}
    revisions: dict[str, AssertionRevision] = {}
    source_versions: dict[str, SourceVersion] = {}
    evidence: dict[str, EvidenceReference] = {}

    # --- Core source files -------------------------------------------------
    _ingest(project_root / "ontology" / "concepts.yaml", Concept, concepts, kind="concept")
    _ingest(project_root / "ontology" / "properties.yaml", Property, properties, kind="property")
    _ingest(project_root / "ontology" / "sources.yaml", Source, sources, kind="source")
    source_versions_dir = project_root / "source_versions"
    if source_versions_dir.exists():
        for version_file in sorted(source_versions_dir.glob("*.yaml")):
            _ingest(version_file, SourceVersion, source_versions, kind="source version")
    _ingest(project_root / "rules" / "defeasible.yaml", DefeasibleRule, rules, kind="rule")
    assertions_dir = project_root / "assertions"
    if assertions_dir.exists():
        for assertion_file in sorted(assertions_dir.glob("*.yaml")):
            _ingest(assertion_file, Assertion, assertions, kind="assertion")
    revisions_dir = project_root / "revisions"
    if revisions_dir.exists():
        for revision_file in sorted(revisions_dir.glob("*.yaml")):
            _ingest(revision_file, AssertionRevision, revisions, kind="revision")
    evidence_dir = project_root / "evidence"
    if evidence_dir.exists():
        for evidence_file in sorted(evidence_dir.glob("*.yaml")):
            _ingest(evidence_file, EvidenceReference, evidence, kind="evidence")

    facts_dir = project_root / "facts"
    if facts_dir.exists():
        for fact_file in sorted(facts_dir.glob("*.yaml")):
            _ingest(fact_file, Entity, entities, kind="entity")

    # --- Domain bundles under datasets/<domain>/ ---------------------------
    targets: dict[str, dict] = {
        "concepts": concepts,
        "properties": properties,
        "sources": sources,
        "rules": rules,
        "entities": entities,
        "assertions": assertions,
        "revisions": revisions,
        "source_versions": source_versions,
        "evidence": evidence,
    }
    datasets_dir = project_root / "datasets"
    if datasets_dir.exists():
        for domain_dir in sorted(p for p in datasets_dir.iterdir() if p.is_dir()):
            for yaml_file in sorted(domain_dir.glob("*.yaml")):
                spec = _DATASET_TYPES.get(yaml_file.stem)
                if spec is None:
                    raise ValueError(
                        f"{yaml_file}: unknown dataset file {yaml_file.name!r}; "
                        f"expected one of {sorted(_DATASET_TYPES)}"
                    )
                model, attr, kind = spec
                _ingest(yaml_file, model, targets[attr], kind=kind)

    for source in sources.values():
        snapshot = SourceVersion(source=source)
        existing = source_versions.get(snapshot.id)
        if existing is not None and existing != snapshot:
            raise ValueError(f"Conflicting source version snapshot for {snapshot.id!r}")
        source_versions[snapshot.id] = snapshot

    kg = KnowledgeGraph(
        concepts=concepts,
        properties=properties,
        entities=entities,
        rules=rules,
        sources=sources,
        assertions=list(assertions.values()),
        revisions=list(revisions.values()),
        source_versions=list(source_versions.values()),
        evidence=list(evidence.values()),
    )

    errors = kg.validate_references()
    if errors:
        raise ValueError("KG cross-reference errors:\n" + "\n".join(f"  - {e}" for e in errors))

    return kg

"""Preview and apply the legacy-to-canonical knowledge migration."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from orchestrator.knowledge_growth import KnowledgeCandidate

from .build import _SOURCE_DIRS, source_fingerprint
from .loader import load_kg
from .schema import (
    Assertion,
    AssertionRevision,
    BooleanValue,
    EvidenceReference,
    KnowledgeGraph,
    source_version_id,
)


class MigrationPreview(BaseModel):
    """Read-only migration plan and reconciliation numbers."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source_fingerprint: str
    assertion_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    candidate_ids: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    quarantined: list[str] = Field(default_factory=list)
    files_to_change: list[str] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)

    @property
    def has_changes(self) -> bool:
        return bool(self.assertion_ids or self.candidate_ids or self.files_to_change)


class MigrationResult(MigrationPreview):
    """Migration outcome with backup and post-apply information."""

    applied: bool
    backup_path: str | None = None
    after_fingerprint: str | None = None


@dataclass
class _LegacyAssertion:
    path: Path
    records: list[dict[str, Any]]
    entity_index: int
    list_name: str
    assertion_index: int
    assertion: Assertion
    evidence: list[EvidenceReference]
    source_ids: list[str]
    raw_key: str


@dataclass
class _MigrationPlan:
    root: Path
    before_fingerprint: str
    kg: KnowledgeGraph
    legacy: list[_LegacyAssertion] = field(default_factory=list)
    removals: dict[Path, set[tuple[int, str, int]]] = field(default_factory=dict)
    candidate_writes: dict[Path, bytes] = field(default_factory=dict)
    quarantined: list[str] = field(default_factory=list)
    source_ids: set[str] = field(default_factory=set)

    def preview(self) -> MigrationPreview:
        assertions = {item.assertion.id for item in self.legacy}
        evidence = {evidence.id for item in self.legacy for evidence in item.evidence}
        files = {str(path.relative_to(self.root).as_posix()) for path in self.removals}
        files.update(path.relative_to(self.root).as_posix() for path in self.candidate_writes)
        if assertions:
            files.update(
                {
                    "assertions/legacy-migration.yaml",
                    "evidence/legacy-migration.yaml",
                    "revisions/legacy-migration.yaml",
                }
            )
        return MigrationPreview(
            source_fingerprint=self.before_fingerprint,
            assertion_ids=sorted(assertions),
            evidence_ids=sorted(evidence),
            candidate_ids=sorted(
                path.stem for path in self.candidate_writes if path.parent == self.root / "candidates"
            ),
            source_ids=sorted(self.source_ids),
            quarantined=sorted(self.quarantined),
            files_to_change=sorted(files),
            counts={
                "legacy_assertions": len(assertions),
                "evidence": len(evidence),
                "candidates": len(self.candidate_writes),
                "quarantined": len(self.quarantined),
                "sources": len(self.source_ids),
            },
        )


def _entity_files(root: Path) -> list[Path]:
    paths = list((root / "facts").glob("*.yaml")) if (root / "facts").exists() else []
    datasets = root / "datasets"
    if datasets.exists():
        paths.extend(sorted(datasets.glob("*/entities.yaml")))
    return sorted(paths)


def _source_files(root: Path) -> list[Path]:
    paths: list[Path] = []
    for directory in ("ontology", "datasets"):
        base = root / directory
        if base.exists():
            paths.extend(
                path
                for path in base.rglob("sources.yaml")
                if path.is_file()
            )
    return sorted(paths)


def _load_list(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    value = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise ValueError(f"{path}: expected a YAML list of objects")
    return value


def _resolve_source_id(kg: KnowledgeGraph, value: str) -> str | None:
    if value in kg.sources:
        return value
    prefixed = f"source_{value}"
    return prefixed if prefixed in kg.sources else None


def _is_synthetic_source(source) -> bool:
    url = (source.url or "").casefold()
    title = source.title.casefold()
    return (
        url.startswith(("fixture:", "synthetic:", "test:"))
        or "example.org" in url
        or "synthetic" in title
    )


def _legacy_evidence(
    kg: KnowledgeGraph,
    *,
    path: Path,
    entity_id: str,
    property_id: str,
    polarity: str,
    assertion_index: int,
    raw: dict[str, Any],
) -> tuple[list[EvidenceReference], list[str], list[str]]:
    values: list[str] = []
    source_ref = raw.get("source_ref")
    if isinstance(source_ref, str):
        values.append(source_ref)
    source_values = raw.get("sources", [])
    if isinstance(source_values, list):
        values.extend(value for value in source_values if isinstance(value, str))
    evidence: list[EvidenceReference] = []
    resolved_ids: list[str] = []
    errors: list[str] = []
    for value in dict.fromkeys(values):
        source_id = _resolve_source_id(kg, value)
        if source_id is None:
            errors.append(
                f"{path.relative_to(path.parents[2] if len(path.parents) > 2 else path.parent)}: "
                f"{entity_id}.{property_id}: unknown source {value!r}"
            )
            continue
        source = kg.sources[source_id]
        if _is_synthetic_source(source):
            errors.append(f"{entity_id}.{property_id}: synthetic source {source_id!r}")
            continue
        version_id = source_version_id(source.id, source.version)
        passage = (
            f"legacy-reference:{entity_id}:{property_id}:{polarity}:{assertion_index}:{source_id}"
        )
        evidence.append(
            EvidenceReference(
                origin="manual",
                source_version_id=version_id,
                work_id=source_id,
                passage=passage,
            )
        )
        resolved_ids.append(source_id)
    return evidence, resolved_ids, errors


def _plan(root: Path) -> _MigrationPlan:
    root = root.resolve()
    kg = load_kg(root)
    plan = _MigrationPlan(root=root, before_fingerprint=source_fingerprint(root), kg=kg)
    migration_time = datetime.now(UTC)
    for path in _entity_files(root):
        records = _load_list(path)
        for entity_index, record in enumerate(records):
            entity_id = record.get("id")
            if not isinstance(entity_id, str) or entity_id not in kg.entities:
                continue
            for list_name, polarity in (("hasProperty", "positive"), ("lacksProperty", "negative")):
                values = record.get(list_name, [])
                if not isinstance(values, list):
                    plan.quarantined.append(f"{path.name}:{entity_id}.{list_name}: invalid list")
                    continue
                for assertion_index, raw in enumerate(values):
                    if not isinstance(raw, dict) or not isinstance(raw.get("property"), str):
                        plan.quarantined.append(
                            f"{path.name}:{entity_id}.{list_name}[{assertion_index}]: invalid assertion"
                        )
                        continue
                    property_id = raw["property"]
                    relation = kg.properties.get(property_id)
                    if relation is None or relation.object_type != "boolean":
                        plan.quarantined.append(
                            f"{entity_id}.{property_id}: unsupported or unknown boolean property"
                        )
                        continue
                    evidence, source_ids, errors = _legacy_evidence(
                        kg,
                        path=path,
                        entity_id=entity_id,
                        property_id=property_id,
                        polarity=polarity,
                        assertion_index=assertion_index,
                        raw=raw,
                    )
                    if errors:
                        plan.quarantined.extend(errors)
                        continue
                    assertion = Assertion(
                        subject=entity_id,
                        predicate=property_id,
                        object=BooleanValue(value=True),
                        polarity=polarity,
                        evidence_ids=[item.id for item in evidence],
                    )
                    item = _LegacyAssertion(
                        path=path,
                        records=records,
                        entity_index=entity_index,
                        list_name=list_name,
                        assertion_index=assertion_index,
                        assertion=assertion,
                        evidence=evidence,
                        source_ids=source_ids,
                        raw_key=f"{path}:{entity_id}:{list_name}:{assertion_index}",
                    )
                    existing = next(
                        (candidate for candidate in kg.assertions if candidate.id == assertion.id),
                        None,
                    )
                    if existing is not None and existing != assertion:
                        plan.quarantined.append(
                            f"{entity_id}.{property_id}: assertion id collision {assertion.id}"
                        )
                        continue
                    if existing is None:
                        plan.legacy.append(item)
                        plan.removals.setdefault(path, set()).add(
                            (entity_index, list_name, assertion_index)
                        )
                        plan.source_ids.update(source_ids)

    candidates_dir = root / "candidates"
    if candidates_dir.exists():
        for path in sorted(candidates_dir.glob("*.yaml")):
            try:
                candidate = KnowledgeCandidate.model_validate(
                    yaml.safe_load(path.read_text(encoding="utf-8"))
                )
            except Exception as exc:
                plan.quarantined.append(f"{path.name}: candidate quarantine ({exc})")
                continue
            normalized = yaml.safe_dump(
                candidate.model_dump(mode="json"), sort_keys=False, allow_unicode=True
            ).encode("utf-8")
            if normalized != path.read_bytes():
                plan.candidate_writes[path] = normalized

    # Keep the timestamp in the plan only through generated revision contents;
    # it is intentionally not used to decide whether a second run is a no-op.
    _ = migration_time
    return plan


def preview_migration(project_root: Path) -> MigrationPreview:
    """Inspect legacy data without writing any file."""
    return _plan(project_root).preview()


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(content)
    os.replace(temporary, path)


def _yaml_bytes(values: list[BaseModel]) -> bytes:
    return yaml.safe_dump(
        [value.model_dump(mode="json") for value in values],
        sort_keys=False,
        allow_unicode=True,
    ).encode("utf-8")


def _prepare_writes(plan: _MigrationPlan) -> dict[Path, bytes]:
    writes = dict(plan.candidate_writes)
    if not plan.legacy:
        return writes
    existing_assertions = list(plan.kg.assertions)
    existing_evidence = list(plan.kg.evidence)
    existing_revisions = list(plan.kg.revisions)
    assertion_ids = {item.id for item in existing_assertions}
    evidence_ids = {item.id for item in existing_evidence}
    revision_ids = {item.id for item in existing_revisions}
    new_assertions = [item.assertion for item in plan.legacy if item.assertion.id not in assertion_ids]
    new_evidence = [
        evidence
        for item in plan.legacy
        for evidence in item.evidence
        if evidence.id not in evidence_ids
    ]
    recorded_at = datetime.now(UTC)
    new_revisions: list[AssertionRevision] = []
    for item in plan.legacy:
        revision = AssertionRevision(
            assertion_id=item.assertion.id,
            recorded_at=recorded_at,
            decision="accepted",
            reason="Legacy assertion migrated; original source references retained.",
            evidence_ids=[evidence.id for evidence in item.evidence],
        )
        if revision.id not in revision_ids:
            new_revisions.append(revision)
            revision_ids.add(revision.id)
    if new_assertions:
        writes[plan.root / "assertions" / "legacy-migration.yaml"] = _yaml_bytes(
            new_assertions
        )
    if new_evidence:
        writes[plan.root / "evidence" / "legacy-migration.yaml"] = _yaml_bytes(
            new_evidence
        )
    if new_revisions:
        writes[plan.root / "revisions" / "legacy-migration.yaml"] = _yaml_bytes(
            new_revisions
        )

    grouped: dict[Path, list[dict[str, Any]]] = {}
    for path in plan.removals:
        records = _load_list(path)
        removals = plan.removals[path]
        for index, record in enumerate(records):
            for list_name in ("hasProperty", "lacksProperty"):
                values = record.get(list_name)
                if not isinstance(values, list):
                    continue
                record[list_name] = [
                    item
                    for item_index, item in enumerate(values)
                    if (index, list_name, item_index) not in removals
                ]
                if not record[list_name]:
                    record.pop(list_name, None)
        grouped[path] = records
    for path, records in grouped.items():
        writes[path] = yaml.safe_dump(
            records, sort_keys=False, allow_unicode=True
        ).encode("utf-8")
    return writes


def _validate_overlay(root: Path, writes: dict[Path, bytes]) -> KnowledgeGraph:
    with tempfile.TemporaryDirectory(prefix="logos-migration-") as directory:
        overlay = Path(directory)
        for source_dir in _SOURCE_DIRS:
            source = root / source_dir
            if source.exists():
                shutil.copytree(source, overlay / source_dir)
        for path, content in writes.items():
            relative = path.relative_to(root)
            _atomic_write(overlay / relative, content)
        return load_kg(overlay)


def apply_migration(project_root: Path, *, confirm: bool = False) -> MigrationResult:
    """Apply the preview only after explicit confirmation and verify all IDs."""
    if not confirm:
        raise ValueError("Migration is mutation-capable; pass confirm=True explicitly")
    plan = _plan(project_root)
    preview = plan.preview()
    if not preview.has_changes:
        return MigrationResult(
            **preview.model_dump(), applied=False, backup_path=None, after_fingerprint=source_fingerprint(plan.root)
        )

    writes = _prepare_writes(plan)
    overlay = _validate_overlay(plan.root, writes)
    expected_ids = set(preview.assertion_ids)
    actual_ids = {item.id for item in overlay.assertions}
    if not expected_ids <= actual_ids:
        raise ValueError("Migration ID reconciliation failed for assertions")

    backup = plan.root / "migration" / "backups" / plan.before_fingerprint
    if backup.exists():
        raise FileExistsError(f"Migration backup already exists: {backup}")
    backup.mkdir(parents=True, exist_ok=False)
    original: dict[Path, bytes | None] = {}
    try:
        for path in writes:
            original[path] = path.read_bytes() if path.exists() else None
            if path.exists():
                destination = backup / path.relative_to(plan.root)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, destination)
        for path, content in writes.items():
            _atomic_write(path, content)
        after = load_kg(plan.root)
        if not expected_ids <= {item.id for item in after.assertions}:
            raise ValueError("Migration ID reconciliation failed after publication")
        after_fingerprint = source_fingerprint(plan.root)
        report_path = plan.root / "migration" / "last-report.json"
        _atomic_write(
            report_path,
            json.dumps(
                {
                    "before_fingerprint": plan.before_fingerprint,
                    "after_fingerprint": after_fingerprint,
                    "assertion_ids": preview.assertion_ids,
                    "candidate_ids": preview.candidate_ids,
                    "quarantined": preview.quarantined,
                },
                indent=2,
                ensure_ascii=False,
            ).encode("utf-8"),
        )
    except Exception:
        for path, content in original.items():
            if content is None:
                if path.exists():
                    path.unlink()
            else:
                _atomic_write(path, content)
        raise

    return MigrationResult(
        **preview.model_dump(),
        applied=True,
        backup_path=str(backup),
        after_fingerprint=after_fingerprint,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Mutationsfreie Vorschau oder ausdrücklich bestätigte Legacy-Migration."
    )
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--apply", action="store_true", help="Migration anwenden")
    parser.add_argument("--confirm", action="store_true", help="erforderliche explizite Bestätigung")
    args = parser.parse_args(argv)
    try:
        result = apply_migration(args.project_root, confirm=args.confirm) if args.apply else preview_migration(args.project_root)
    except (OSError, ValueError) as exc:
        print(f"Migration abgebrochen: {exc}", file=sys.stderr)
        return 2
    print(result.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

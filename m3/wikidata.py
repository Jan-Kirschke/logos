"""Offline Wikidata seed manifests, normalization, and controlled import."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .loader import load_kg

_QID = re.compile(r"Q[1-9][0-9]*$")
_PID = re.compile(r"P[1-9][0-9]*$")


class WikidataStatement(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    statement_id: str
    value: dict[str, object]
    rank: Literal["preferred", "normal", "deprecated"] = "normal"
    references: list[dict[str, object]] = Field(default_factory=list)
    qualifiers: dict[str, list[dict[str, object]]] = Field(default_factory=dict)

    @field_validator("statement_id")
    @classmethod
    def _statement_id_is_nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Wikidata statement_id must not be empty")
        return value


class WikidataItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    lastrevid: int = Field(ge=1)
    entity_kind: Literal["class", "individual"]
    labels: dict[str, str]
    aliases: dict[str, list[str]] = Field(default_factory=dict)
    claims: dict[str, list[WikidataStatement]] = Field(default_factory=dict)

    @field_validator("id")
    @classmethod
    def _qid_is_valid(cls, value: str) -> str:
        if not _QID.fullmatch(value):
            raise ValueError(f"invalid Wikidata Q-ID: {value!r}")
        return value

    @field_validator("claims")
    @classmethod
    def _property_ids_are_valid(cls, value: dict[str, list[WikidataStatement]]):
        for property_id in value:
            if not _PID.fullmatch(property_id):
                raise ValueError(f"invalid Wikidata P-ID: {property_id!r}")
        return value

    @model_validator(mode="after")
    def _has_label(self) -> WikidataItem:
        if not self.labels or any(not value.strip() for value in self.labels.values()):
            raise ValueError("Wikidata items need at least one non-empty label")
        return self


class SeedMapping(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    qid: str
    local_id: str
    local_kind: Literal["concept", "entity"]
    expected_entity_kind: Literal["class", "individual"]

    @field_validator("qid")
    @classmethod
    def _qid_is_valid(cls, value: str) -> str:
        if not _QID.fullmatch(value):
            raise ValueError(f"invalid seed mapping Q-ID: {value!r}")
        return value

    @field_validator("local_id")
    @classmethod
    def _local_id_is_nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("seed mapping local_id must not be empty")
        return value


class NormalizedStatement(BaseModel):
    """A Wikidata statement with its external context retained verbatim."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    item_qid: str
    statement_id: str
    property_id: str
    value: dict[str, object]
    rank: Literal["preferred", "normal", "deprecated"]
    references: list[dict[str, object]]
    qualifiers: dict[str, list[dict[str, object]]]
    validity: dict[str, object] | None = None
    deferred_reason: str | None = None


class NormalizedSeedItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    qid: str
    local_id: str
    local_kind: Literal["concept", "entity"]
    label: str
    aliases: list[str]
    external_ids: dict[str, str]
    type_ids: list[str] = Field(default_factory=list)
    parent_type_ids: list[str] = Field(default_factory=list)
    statements: list[NormalizedStatement] = Field(default_factory=list)


class SeedNormalization(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    dataset_id: str
    version: str
    snapshot_sha256: str
    items: list[NormalizedSeedItem]
    deferred: list[NormalizedStatement] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class WikidataSeedManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    dataset_id: str
    version: str
    domain: str
    source: Literal["Wikidata"] = "Wikidata"
    source_url: str = "https://www.wikidata.org/"
    retrieved_at: str
    snapshot_file: str
    snapshot_sha256: str
    allowed_qids: list[str]
    item_count: int = Field(ge=1)
    max_items: int = Field(ge=1)
    max_statements: int = Field(ge=0)
    mapping_version: str
    property_mappings: dict[str, str] = Field(default_factory=dict)
    type_mappings: dict[str, str] = Field(default_factory=dict)
    mappings: list[SeedMapping]
    is_frozen: bool = True

    @field_validator("snapshot_file")
    @classmethod
    def _snapshot_path_is_local(cls, value: str) -> str:
        path = Path(value)
        if path.name != value or path.suffix != ".jsonl":
            raise ValueError("snapshot_file must be a local JSONL filename")
        return value

    @field_validator("allowed_qids")
    @classmethod
    def _qids_are_unique(cls, values: list[str]) -> list[str]:
        if any(not _QID.fullmatch(value) for value in values):
            raise ValueError("allowed_qids must contain valid Q-IDs")
        if len(values) != len(set(values)):
            raise ValueError("allowed_qids must be unique")
        return values

    @field_validator("snapshot_sha256")
    @classmethod
    def _checksum_is_sha256(cls, value: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{64}", value):
            raise ValueError("snapshot_sha256 must be a lowercase SHA-256 digest")
        return value

    @field_validator("property_mappings")
    @classmethod
    def _property_mappings_are_valid(cls, values: dict[str, str]) -> dict[str, str]:
        if any(not _PID.fullmatch(key) or not value.strip() for key, value in values.items()):
            raise ValueError("property_mappings must map P-IDs to non-empty local relations")
        return values

    @field_validator("type_mappings")
    @classmethod
    def _type_mappings_are_valid(cls, values: dict[str, str]) -> dict[str, str]:
        if any(not _QID.fullmatch(key) or not value.strip() for key, value in values.items()):
            raise ValueError("type_mappings must map Q-IDs to non-empty local concepts")
        return values

    @model_validator(mode="after")
    def _limits_and_mappings_match(self) -> WikidataSeedManifest:
        if self.item_count != len(self.allowed_qids):
            raise ValueError("item_count must equal the allowed Q-ID count")
        if self.item_count > self.max_items:
            raise ValueError("item_count exceeds max_items")
        mapping_qids = [mapping.qid for mapping in self.mappings]
        if len(mapping_qids) != len(set(mapping_qids)):
            raise ValueError("seed mappings must be unique per Q-ID")
        if set(mapping_qids) != set(self.allowed_qids):
            raise ValueError("every allowed Q-ID needs exactly one local mapping")
        return self


class SeedVerification(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    dataset_id: str
    version: str
    snapshot_sha256: str
    qids: list[str]
    statement_count: int
    mapping_count: int
    class_qids: list[str]
    individual_qids: list[str]


class SeedImportPreview(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    verification: SeedVerification
    normalization: SeedNormalization
    changes: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)


class SeedImportResult(SeedImportPreview):
    applied: bool
    published_version: str | None = None


def load_seed_manifest(seed_dir: Path) -> WikidataSeedManifest:
    """Load and validate only the manifest; no network access is performed."""
    path = seed_dir / "manifest.json"
    return WikidataSeedManifest.model_validate(json.loads(path.read_text(encoding="utf-8")))


def _date_qualifier(value: dict[str, object]) -> dict[str, str] | None:
    raw = value.get("time")
    if not isinstance(raw, str):
        return None
    text = raw.lstrip("+").split("T", 1)[0]
    if re.fullmatch(r"[0-9]{4}-00-00", text):
        return {"value": text[:4], "precision": "year"}
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-00", text):
        return {"value": text[:7], "precision": "month"}
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        return {"value": text, "precision": "day"}
    return None


def _statement_validity(
    qualifiers: dict[str, list[dict[str, object]]],
) -> tuple[dict[str, object] | None, str | None]:
    supported = {"P580": "valid_from", "P582": "valid_to"}
    unsupported = sorted(set(qualifiers) - set(supported))
    if unsupported:
        return None, "unsupported qualifiers: " + ", ".join(unsupported)
    values: dict[str, object] = {}
    for property_id, target in supported.items():
        entries = qualifiers.get(property_id, [])
        if not entries:
            continue
        parsed = _date_qualifier(entries[0])
        if parsed is None:
            return None, f"unrecognized temporal qualifier {property_id}"
        values[target] = parsed
    if not values:
        return None, None
    return {"kind": "interval", **values}, None


def verify_seed_fixture(seed_dir: Path, *, project_root: Path | None = None) -> SeedVerification:
    """Verify checksum, scope, revisions, limits, and class/individual mapping."""
    seed_dir = seed_dir.resolve()
    manifest = load_seed_manifest(seed_dir)
    snapshot_path = seed_dir / manifest.snapshot_file
    raw = snapshot_path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != manifest.snapshot_sha256:
        raise ValueError(
            f"Wikidata snapshot checksum mismatch: expected {manifest.snapshot_sha256}, got {digest}"
        )

    items: list[WikidataItem] = []
    for line_number, line in enumerate(raw.decode("utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            items.append(WikidataItem.model_validate(json.loads(line)))
        except Exception as exc:
            raise ValueError(f"{snapshot_path}:{line_number}: invalid item: {exc}") from exc
    if len(items) != manifest.item_count:
        raise ValueError("snapshot item count does not match the manifest")
    qids = [item.id for item in items]
    if set(qids) != set(manifest.allowed_qids):
        raise ValueError("snapshot Q-IDs exceed or omit the manifest allowlist")
    if len(qids) != len(set(qids)):
        raise ValueError("snapshot contains duplicate Q-IDs")
    statement_count = sum(
        len(statements) for item in items for statements in item.claims.values()
    )
    if statement_count > manifest.max_statements:
        raise ValueError("snapshot exceeds max_statements")

    items_by_id = {item.id: item for item in items}
    kg = load_kg(project_root) if project_root is not None else None
    for mapping in manifest.mappings:
        item = items_by_id[mapping.qid]
        if item.entity_kind != mapping.expected_entity_kind:
            raise ValueError(
                f"{mapping.qid}: expected {mapping.expected_entity_kind}, got {item.entity_kind}"
            )
        if kg is not None:
            nodes = kg.concepts if mapping.local_kind == "concept" else kg.entities
            if mapping.local_id not in nodes:
                raise ValueError(
                    f"{mapping.qid}: local {mapping.local_kind} {mapping.local_id!r} does not exist"
                )

    return SeedVerification(
        dataset_id=manifest.dataset_id,
        version=manifest.version,
        snapshot_sha256=digest,
        qids=sorted(qids),
        statement_count=statement_count,
        mapping_count=len(manifest.mappings),
        class_qids=sorted(item.id for item in items if item.entity_kind == "class"),
        individual_qids=sorted(item.id for item in items if item.entity_kind == "individual"),
    )


def normalize_seed_fixture(
    seed_dir: Path, *, project_root: Path | None = None
) -> SeedNormalization:
    """Normalize a verified frozen snapshot without network or implicit merges."""
    seed_dir = seed_dir.resolve()
    manifest = load_seed_manifest(seed_dir)
    verification = verify_seed_fixture(seed_dir, project_root=project_root)
    raw_items = [
        json.loads(line)
        for line in (seed_dir / manifest.snapshot_file).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    items = [WikidataItem.model_validate(raw) for raw in raw_items]
    mappings = {mapping.qid: mapping for mapping in manifest.mappings}
    normalized: list[NormalizedSeedItem] = []
    deferred: list[NormalizedStatement] = []
    warnings: list[str] = []
    labels_seen: dict[str, str] = {}

    for item in items:
        mapping = mappings[item.id]
        label = item.labels.get("en") or item.labels[sorted(item.labels)[0]]
        aliases = sorted(
            {
                alias
                for values in item.aliases.values()
                for alias in values
                if alias.strip() and alias.casefold() != label.casefold()
            }
        )
        for surface in [label, *aliases]:
            key = " ".join(surface.casefold().split())
            previous = labels_seen.get(key)
            if previous is not None and previous != item.id:
                warnings.append(f"label collision retained: {surface!r} -> {previous}, {item.id}")
            labels_seen[key] = item.id

        type_ids: list[str] = []
        parent_type_ids: list[str] = []
        statements: list[NormalizedStatement] = []
        for property_id, property_statements in sorted(item.claims.items()):
            relation = manifest.property_mappings.get(property_id)
            for statement in property_statements:
                validity, validity_error = _statement_validity(statement.qualifiers)
                reason = validity_error
                value_id = statement.value.get("id")
                if statement.value.get("somevalue") or statement.value.get("novalue"):
                    reason = "somevalue/novalue is not an active value"
                elif relation in {"instance_of", "subclass_of"}:
                    if not isinstance(value_id, str) or value_id not in manifest.type_mappings:
                        reason = reason or "unmapped type target"
                    else:
                        target = manifest.type_mappings[value_id]
                        if relation == "instance_of":
                            type_ids.append(target)
                        else:
                            parent_type_ids.append(target)
                elif relation is None:
                    reason = reason or "unmapped Wikidata property"
                if statement.rank == "deprecated":
                    reason = reason or "deprecated statement"
                normalized_statement = NormalizedStatement(
                    item_qid=item.id,
                    statement_id=statement.statement_id,
                    property_id=property_id,
                    value=statement.value,
                    rank=statement.rank,
                    references=statement.references,
                    qualifiers=statement.qualifiers,
                    validity=validity,
                    deferred_reason=reason,
                )
                statements.append(normalized_statement)
                if reason is not None:
                    deferred.append(normalized_statement)

        normalized.append(
            NormalizedSeedItem(
                qid=item.id,
                local_id=mapping.local_id,
                local_kind=mapping.local_kind,
                label=label,
                aliases=aliases,
                external_ids={"wikidata": item.id},
                type_ids=list(dict.fromkeys(type_ids)),
                parent_type_ids=list(dict.fromkeys(parent_type_ids)),
                statements=statements,
            )
        )

    return SeedNormalization(
        dataset_id=manifest.dataset_id,
        version=manifest.version,
        snapshot_sha256=verification.snapshot_sha256,
        items=normalized,
        deferred=deferred,
        warnings=sorted(set(warnings)),
    )


def _local_files(root: Path, kind: str) -> list[Path]:
    names = {"concept": "concepts.yaml", "entity": "entities.yaml"}
    paths: list[Path] = []
    ontology = root / "ontology" / names[kind]
    if ontology.exists():
        paths.append(ontology)
    if kind == "entity" and (root / "facts").exists():
        paths.extend(sorted((root / "facts").glob("*.yaml")))
    datasets = root / "datasets"
    if datasets.exists():
        paths.extend(sorted(datasets.glob(f"*/{names[kind]}")))
    return paths


def _find_local_record(
    root: Path, kind: str, local_id: str
) -> tuple[Path, list[dict[str, object]], dict[str, object]] | None:
    for path in _local_files(root, kind):
        records = yaml.safe_load(path.read_text(encoding="utf-8")) or []
        if not isinstance(records, list):
            raise ValueError(f"{path}: expected a YAML list")
        for record in records:
            if isinstance(record, dict) and record.get("id") == local_id:
                return path, records, record
    return None


def _seed_source_id(manifest: WikidataSeedManifest) -> str:
    value = re.sub(r"[^a-z0-9]+", "_", manifest.dataset_id.casefold()).strip("_")
    return f"wikidata_seed_{value}"


def _seed_source_record(manifest: WikidataSeedManifest) -> dict[str, object]:
    retrieved = manifest.retrieved_at[:10]
    return {
        "id": _seed_source_id(manifest),
        "type": "manual",
        "url": manifest.source_url,
        "title": f"Wikidata seed {manifest.dataset_id}",
        "authors": ["Wikidata contributors"],
        "publish_date": retrieved,
        "retrieved_date": retrieved,
        "version": manifest.version,
        "metrics": {"peer_reviewed": False},
    }


def _source_file(root: Path, domain: str) -> Path:
    domain_path = root / "datasets" / domain / "sources.yaml"
    if domain_path.exists():
        return domain_path
    return root / "ontology" / "sources.yaml"


def _preview_import(
    root: Path,
    manifest: WikidataSeedManifest,
    normalization: SeedNormalization,
    verification: SeedVerification,
) -> SeedImportPreview:
    changes: list[str] = []
    conflicts: list[str] = []
    for item in normalization.items:
        found = _find_local_record(root, item.local_kind, item.local_id)
        if found is None:
            conflicts.append(f"missing local {item.local_kind}: {item.local_id}")
            continue
        _path, _records, record = found
        existing_ids = record.get("external_ids", {})
        if not isinstance(existing_ids, dict):
            conflicts.append(f"{item.local_id}: external_ids is not a mapping")
        elif existing_ids.get("wikidata") not in (None, item.qid):
            conflicts.append(
                f"{item.local_id}: Wikidata ID conflict ({existing_ids.get('wikidata')} != {item.qid})"
            )
        elif existing_ids.get("wikidata") != item.qid:
            changes.append(f"link {item.qid} -> {item.local_id}")
        labels_key = "labels" if item.local_kind == "entity" else "aliases"
        current_labels = record.get(labels_key, [])
        if not isinstance(current_labels, list):
            conflicts.append(f"{item.local_id}: {labels_key} is not a list")
            continue
        desired = [item.label, *item.aliases] if item.local_kind == "entity" else item.aliases
        if any(value not in current_labels for value in desired):
            changes.append(f"aliases {item.qid} -> {item.local_id}")

    source_path = _source_file(root, manifest.domain)
    sources = yaml.safe_load(source_path.read_text(encoding="utf-8")) if source_path.exists() else []
    sources = sources or []
    existing = next(
        (
            source
            for source in sources
            if isinstance(source, dict) and source.get("id") == _seed_source_id(manifest)
        ),
        None,
    )
    expected_source = _seed_source_record(manifest)
    if existing is None:
        changes.append(f"seed provenance -> {source_path.relative_to(root).as_posix()}")
    elif existing != expected_source:
        conflicts.append(f"seed provenance conflict: {_seed_source_id(manifest)}")

    return SeedImportPreview(
        verification=verification,
        normalization=normalization,
        changes=sorted(set(changes)),
        conflicts=sorted(set(conflicts)),
    )


def _copy_sources(root: Path, target: Path) -> None:
    from .build import _SOURCE_DIRS

    target.mkdir(parents=True, exist_ok=True)
    for directory in _SOURCE_DIRS:
        source = root / directory
        if source.exists():
            shutil.copytree(source, target / directory)


def _apply_import_to_tree(
    root: Path, manifest: WikidataSeedManifest, normalization: SeedNormalization
) -> None:
    for item in normalization.items:
        found = _find_local_record(root, item.local_kind, item.local_id)
        if found is None:
            raise ValueError(f"missing local {item.local_kind}: {item.local_id}")
        path, records, record = found
        external_ids = record.setdefault("external_ids", {})
        if not isinstance(external_ids, dict):
            raise ValueError(f"{item.local_id}: external_ids is not a mapping")
        current = external_ids.get("wikidata")
        if current not in (None, item.qid):
            raise ValueError(f"{item.local_id}: conflicting Wikidata identity")
        external_ids["wikidata"] = item.qid
        labels_key = "labels" if item.local_kind == "entity" else "aliases"
        labels = record.setdefault(labels_key, [])
        if not isinstance(labels, list):
            raise ValueError(f"{item.local_id}: {labels_key} is not a list")
        desired = [item.label, *item.aliases] if item.local_kind == "entity" else item.aliases
        record[labels_key] = list(dict.fromkeys([*labels, *desired]))
        path.write_text(yaml.safe_dump(records, sort_keys=False, allow_unicode=True), encoding="utf-8")

    source_path = _source_file(root, manifest.domain)
    sources = yaml.safe_load(source_path.read_text(encoding="utf-8")) if source_path.exists() else []
    sources = sources or []
    expected_source = _seed_source_record(manifest)
    existing = next(
        (
            source
            for source in sources
            if isinstance(source, dict) and source.get("id") == expected_source["id"]
        ),
        None,
    )
    if existing is None:
        sources.append(expected_source)
    elif existing != expected_source:
        raise ValueError(f"seed provenance conflict: {expected_source['id']}")
    source_path.parent.mkdir(parents=True, exist_ok=True)
    source_path.write_text(yaml.safe_dump(sources, sort_keys=False, allow_unicode=True), encoding="utf-8")


def _live_items(
    manifest: WikidataSeedManifest,
    *,
    session=None,
    limit: int | None = None,
) -> list[WikidataItem]:
    if limit is not None and limit > manifest.max_items:
        raise ValueError("live item limit exceeds the manifest limit")
    if session is None:
        import requests

        session = requests.Session()
    items: list[WikidataItem] = []
    mappings = {mapping.qid: mapping for mapping in manifest.mappings}
    for qid in manifest.allowed_qids[: limit or manifest.max_items]:
        response = session.get(
            f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json",
            timeout=15,
        )
        response.raise_for_status()
        entity = response.json()["entities"][qid]
        claims: dict[str, list[WikidataStatement]] = {}
        for property_id, raw_statements in entity.get("claims", {}).items():
            converted: list[WikidataStatement] = []
            for raw in raw_statements:
                mainsnak = raw.get("mainsnak", {})
                value = mainsnak.get("datavalue", {}).get("value", {})
                if isinstance(value, dict) and "id" in value:
                    value = {"id": value["id"]}
                elif not isinstance(value, dict):
                    value = {"raw": value}
                converted.append(
                    WikidataStatement(
                        statement_id=raw.get("id", f"{qid}${property_id}"),
                        value=value,
                        rank=raw.get("rank", "normal"),
                        references=raw.get("references", []),
                        qualifiers=raw.get("qualifiers", {}),
                    )
                )
            claims[property_id] = converted
        items.append(
            WikidataItem(
                id=qid,
                lastrevid=int(entity["lastrevid"]),
                entity_kind=mappings[qid].expected_entity_kind,
                labels={key: value["value"] for key, value in entity.get("labels", {}).items()},
                aliases={
                    key: [entry["value"] for entry in values]
                    for key, values in entity.get("aliases", {}).items()
                },
                claims=claims,
            )
        )
    return items


def import_seed(
    seed_dir: Path,
    project_root: Path,
    *,
    approve: bool = False,
    live: bool = False,
    live_limit: int | None = None,
    session=None,
    stage_builder=None,
    publisher_factory=None,
) -> SeedImportResult:
    """Preview by default; publish only after explicit approval through Publisher."""
    seed_dir = seed_dir.resolve()
    project_root = project_root.resolve()
    manifest = load_seed_manifest(seed_dir)
    if live:
        items = _live_items(manifest, session=session, limit=live_limit)
        with tempfile.TemporaryDirectory(prefix="logos-wikidata-live-") as directory:
            live_dir = Path(directory)
            snapshot = "".join(
                json.dumps(item.model_dump(mode="json"), ensure_ascii=False, separators=(",", ":"))
                + "\n"
                for item in items
            )
            snapshot_path = live_dir / manifest.snapshot_file
            snapshot_path.write_text(snapshot, encoding="utf-8")
            live_manifest = manifest.model_copy(
                update={"snapshot_sha256": hashlib.sha256(snapshot_path.read_bytes()).hexdigest()}
            )
            (live_dir / "manifest.json").write_text(
                json.dumps(live_manifest.model_dump(mode="json")), encoding="utf-8"
            )
            verification = verify_seed_fixture(live_dir, project_root=project_root)
            normalization = normalize_seed_fixture(live_dir, project_root=project_root)
    else:
        verification = verify_seed_fixture(seed_dir, project_root=project_root)
        normalization = normalize_seed_fixture(seed_dir, project_root=project_root)
    preview = _preview_import(project_root, manifest, normalization, verification)
    if not approve:
        return SeedImportResult(**preview.model_dump(), applied=False)
    if preview.conflicts:
        raise ValueError("Seed import has conflicts:\n" + "\n".join(preview.conflicts))
    if not preview.changes:
        return SeedImportResult(**preview.model_dump(), applied=False)

    with tempfile.TemporaryDirectory(prefix="logos-wikidata-import-") as directory:
        source_root = Path(directory)
        _copy_sources(project_root, source_root)
        _apply_import_to_tree(source_root, manifest, normalization)
        if stage_builder is None:
            from .build import stage_build

            stage_builder = stage_build
        if publisher_factory is None:
            from .publisher import Publisher

            publisher_factory = Publisher
        artifacts = stage_builder(project_root, source_root=source_root)
        publication = publisher_factory(project_root).publish(artifacts)

    return SeedImportResult(
        **preview.model_dump(),
        applied=True,
        published_version=publication.fingerprint,
    )


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Begrenzten Wikidata-Seed offline vorschauen oder ausdrücklich freigeben."
    )
    parser.add_argument("--seed-dir", type=Path, required=True)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--approve", action="store_true", help="Seed über den Publisher übernehmen")
    parser.add_argument("--live", action="store_true", help="opt-in begrenzten Live-Abruf aktivieren")
    parser.add_argument("--limit", type=int, default=None, help="zusätzliches Live-Item-Limit")
    args = parser.parse_args(argv)
    try:
        result = import_seed(
            args.seed_dir,
            args.project_root,
            approve=args.approve,
            live=args.live,
            live_limit=args.limit,
        )
    except (OSError, ValueError) as exc:
        print(f"Wikidata-Import abgebrochen: {exc}")
        return 2
    print(result.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

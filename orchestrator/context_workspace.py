"""Validated, reproducible context workspaces, separate from the published KG."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from m3.query import StructuredQuery, query_assertions
from m3.schema import Assertion, AssertionCondition, DatePoint, EntityValue, KnowledgeGraph

LOCATION_RELATION_ID = "located_in"

WorkspaceStatus = Literal["open", "answered", "blocked", "archived"]
AnalysisStatus = Literal["complete", "incomplete", "conflicted", "blocked"]
PremiseKind = Literal[
    "observation", "accepted_assertion", "candidate", "derived", "counterevidence", "unknown"
]
PremiseStatus = Literal["confirmed", "refuted", "unknown", "conflicted", "ungrounded"]


def stable_id(kind: str, content: Any) -> str:
    """Return a stable content-derived ID; callers provide normalized model data."""
    encoded = json.dumps(content, sort_keys=True, separators=(",", ":"), default=str)
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:24]
    return f"{kind}_{digest}"


class ContextScope(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    known_at: datetime | None = None
    valid_at: DatePoint | None = None
    location: str | None = None
    conditions: list[AssertionCondition] = Field(default_factory=list)

    @model_validator(mode="after")
    def normalize_known_at(self) -> ContextScope:
        if self.known_at is not None:
            if self.known_at.tzinfo is None or self.known_at.utcoffset() is None:
                raise ValueError("known_at must include a timezone")
            object.__setattr__(self, "known_at", self.known_at.astimezone(UTC))
        return self


class ContextEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    kind: Literal["observation", "accepted_assertion", "candidate", "derived", "counterevidence"]
    source_ids: list[str] = Field(default_factory=list)
    evidence_reference_ids: list[str] = Field(default_factory=list)
    assertion_id: str | None = None
    premise_id: str | None = None
    truth_status: PremiseStatus = "unknown"
    conditions: list[AssertionCondition] = Field(default_factory=list)
    known_at: datetime | None = None
    valid_at: DatePoint | None = None
    location: str | None = None

    @model_validator(mode="after")
    def separate_global_references(self) -> ContextEvidence:
        if self.kind == "accepted_assertion" and not self.assertion_id:
            raise ValueError("accepted assertion evidence requires a global assertion_id")
        if self.kind not in {"accepted_assertion", "counterevidence"} and self.assertion_id is not None:
            raise ValueError("temporary evidence may not reference a global assertion")
        return self


class PremiseEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    statement: str
    kind: PremiseKind
    status: PremiseStatus = "unknown"
    evidence_ids: list[str] = Field(default_factory=list)
    depends_on: list[str] = Field(default_factory=list)
    conditions: list[AssertionCondition] = Field(default_factory=list)
    required: bool = True


class ContextGap(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    description: str
    premise_id: str | None = None
    reason: Literal["unknown", "ungrounded", "conflicted", "missing_evidence", "scope_mismatch"]


class RuleDerivation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: str
    predicate: str
    rule_id: str | None = None
    truth_status: PremiseStatus
    holds: bool | None = None
    reason: str
    ab_marker: str | None = None
    antecedent_concept: str | None = None
    source_ids: list[str] = Field(default_factory=list)
    assertion_ids: list[str] = Field(default_factory=list)


class WorkspaceSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    path: str
    fingerprint: str
    created: bool


class WorkspaceStore:
    """Store immutable JSON snapshots without access to or mutation of the KG."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def load(self, context_id: str, fingerprint: str) -> ContextWorkspace:
        if not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
            raise ValueError("snapshot fingerprint must be a SHA-256 hex digest")
        path = self.root / stable_id("workspace", context_id) / f"{fingerprint}.json"
        if not path.is_file():
            raise FileNotFoundError(f"workspace snapshot not found: {context_id}/{fingerprint}")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != fingerprint:
            raise ValueError("workspace snapshot fingerprint mismatch")
        workspace = ContextWorkspace.model_validate_json(data)
        if workspace.id != context_id:
            raise ValueError("workspace snapshot context ID mismatch")
        return workspace

    def save(self, workspace: ContextWorkspace, *, dry_run: bool = False) -> WorkspaceSnapshot:
        payload = workspace.model_dump(mode="json")
        encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, indent=2) + "\n"
        content = encoded.encode("utf-8")
        fingerprint = hashlib.sha256(content).hexdigest()
        directory = self.root / stable_id("workspace", workspace.id)
        target = directory / f"{fingerprint}.json"
        created = not target.exists()
        if not created and hashlib.sha256(target.read_bytes()).hexdigest() != fingerprint:
            raise ValueError("existing workspace snapshot fingerprint mismatch")
        if created and not dry_run:
            directory.mkdir(parents=True, exist_ok=True)
            temp_path: str | None = None
            try:
                with tempfile.NamedTemporaryFile("wb", dir=directory, delete=False) as temporary:
                    temp_path = temporary.name
                    temporary.write(content)
                    temporary.flush()
                    os.fsync(temporary.fileno())
                os.replace(temp_path, target)
            finally:
                if temp_path is not None and os.path.exists(temp_path):
                    os.unlink(temp_path)
        return WorkspaceSnapshot(path=str(target), fingerprint=fingerprint, created=created and not dry_run)


class ContextWorkspace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    question: str
    kg_version: str
    scope: ContextScope = Field(default_factory=ContextScope)
    entity_ids: list[str] = Field(default_factory=list)
    premises: list[PremiseEntry] = Field(default_factory=list)
    evidence: list[ContextEvidence] = Field(default_factory=list)
    gaps: list[ContextGap] = Field(default_factory=list)
    status: WorkspaceStatus = "open"
    analysis_status: AnalysisStatus = "incomplete"

    @model_validator(mode="after")
    def validate_references(self) -> ContextWorkspace:
        premise_ids = [item.id for item in self.premises]
        evidence_ids = [item.id for item in self.evidence]
        gap_ids = [item.id for item in self.gaps]
        if len(set(premise_ids)) != len(premise_ids):
            raise ValueError("premise IDs must be unique")
        if len(set(evidence_ids)) != len(evidence_ids):
            raise ValueError("evidence IDs must be unique")
        if len(set(gap_ids)) != len(gap_ids):
            raise ValueError("gap IDs must be unique")
        premises, evidence = set(premise_ids), set(evidence_ids)
        premise_by_id = {item.id: item for item in self.premises}
        for premise in self.premises:
            if not set(premise.evidence_ids) <= evidence:
                raise ValueError(f"premise {premise.id!r} references missing evidence")
            if not set(premise.depends_on) <= premises or premise.id in premise.depends_on:
                raise ValueError(f"premise {premise.id!r} has invalid dependencies")
        for premise in self.premises:
            pending, visited = list(premise.depends_on), set()
            while pending:
                dependency = pending.pop()
                if dependency == premise.id:
                    raise ValueError(f"premise {premise.id!r} has cyclic dependencies")
                if dependency not in visited:
                    visited.add(dependency)
                    pending.extend(premise_by_id[dependency].depends_on)
        for item in self.evidence:
            if item.premise_id is not None and item.premise_id not in premises:
                raise ValueError(f"evidence {item.id!r} references missing premise")
        for gap in self.gaps:
            if gap.premise_id is not None and gap.premise_id not in premises:
                raise ValueError(f"gap {gap.id!r} references missing premise")
        if self.status == "answered" and self.analysis_status != "complete":
            raise ValueError("only a complete workspace can be answered")
        if self.analysis_status == "conflicted" and self.status == "answered":
            raise ValueError("a conflicted workspace cannot be answered")
        return self

    @property
    def global_assertion_ids(self) -> list[str]:
        """Return published assertion references, never temporary workspace items."""
        return list(dict.fromkeys(
            item.assertion_id for item in self.evidence
            if item.kind in {"accepted_assertion", "counterevidence"} and item.assertion_id is not None
        ))

    def transition(self, status: WorkspaceStatus) -> ContextWorkspace:
        allowed = {
            "open": {"answered", "blocked", "archived"},
            "answered": {"archived"},
            "blocked": {"open", "archived"},
            "archived": set(),
        }
        if status not in allowed[self.status]:
            raise ValueError(f"invalid workspace status transition: {self.status} -> {status}")
        updated = self.model_copy(update={"status": status})
        return ContextWorkspace.model_validate(updated.model_dump())


def context_report(workspace: ContextWorkspace, *, fingerprint: str | None = None) -> dict[str, Any]:
    """Return a JSON-safe audit view containing references, never source passages."""
    return {
        "context_id": workspace.id,
        "fingerprint": fingerprint,
        "question": workspace.question,
        "kg_version": workspace.kg_version,
        "workspace_status": workspace.status,
        "analysis_status": workspace.analysis_status,
        "scope": workspace.scope.model_dump(mode="json"),
        "entity_ids": workspace.entity_ids,
        "premises": [item.model_dump(mode="json") for item in workspace.premises],
        "sources": list(dict.fromkeys(
            source_id for item in workspace.evidence for source_id in item.source_ids
        )),
        "evidence": [item.model_dump(mode="json") for item in workspace.evidence],
        "counterevidence": [
            item.model_dump(mode="json") for item in workspace.evidence
            if item.kind == "counterevidence"
        ],
        "open_gaps": [item.model_dump(mode="json") for item in workspace.gaps],
    }


def default_workspace_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "context_workspaces"


def build_context_workspace(
    kg: KnowledgeGraph,
    question: str,
    queries: list[StructuredQuery],
    *,
    entity_ids: list[str] | None = None,
    scope: ContextScope | None = None,
    max_assertions: int = 100,
    ungrounded_premises: list[str] | None = None,
    rule_derivations: list[RuleDerivation] | None = None,
) -> ContextWorkspace:
    """Build a bounded, deterministic workspace from grounded queries or rule derivations."""
    if max_assertions < 1:
        raise ValueError("max_assertions must be positive")
    scope = scope or ContextScope()
    location_condition = None
    if scope.location is not None:
        relation = kg.properties.get(LOCATION_RELATION_ID)
        if relation is None or relation.object_type != "entity":
            raise ValueError(
                f"location scope requires the entity-valued KG property {LOCATION_RELATION_ID!r}"
            )
        if scope.location not in kg.entities:
            raise ValueError(f"unknown location entity {scope.location!r}")
        location_condition = AssertionCondition(
            key=LOCATION_RELATION_ID, value=EntityValue(entity_id=scope.location)
        )
        explicit = [item for item in scope.conditions if item.key == LOCATION_RELATION_ID]
        query_locations = [
            item for query in queries for item in query.conditions
            if item.key == LOCATION_RELATION_ID
        ]
        if any(item != location_condition for item in [*explicit, *query_locations]):
            raise ValueError("query or scope conditions conflict with scope.location")

    known_times = {query.known_at for query in queries if query.known_at is not None}
    if scope.known_at is not None:
        known_times.add(scope.known_at)
    valid_times = {query.valid_at.model_dump_json() for query in queries if query.valid_at is not None}
    if scope.valid_at is not None:
        valid_times.add(scope.valid_at.model_dump_json())
    if len(known_times) > 1 or len(valid_times) > 1:
        raise ValueError("all workspace premises must use the same known_at and valid_at scope")
    scope = ContextScope(
        known_at=next(iter(known_times), None),
        valid_at=scope.valid_at or next((query.valid_at for query in queries if query.valid_at), None),
        location=scope.location,
        conditions=scope.conditions,
    )
    scope_conditions = [*scope.conditions]
    if location_condition is not None and location_condition not in scope_conditions:
        scope_conditions.append(location_condition)
    context_payload: dict[str, Any] = {
        "question": question,
        "queries": [query.model_dump(mode="json") for query in queries],
        "ungrounded_premises": ungrounded_premises or [],
        "scope": scope.model_dump(mode="json"),
    }
    if rule_derivations:
        context_payload["rule_derivations"] = [
            item.model_dump(mode="json") for item in rule_derivations
        ]
    context_id = stable_id("context", context_payload)
    kg_version = stable_id("kg", kg.model_dump(mode="json"))
    known_queries: list[StructuredQuery] = []
    for query in queries:
        data = query.model_dump()
        data.update(
            known_at=query.known_at or scope.known_at,
            valid_at=query.valid_at or scope.valid_at,
            conditions=list({
                item.model_dump_json(): item
                for item in [*scope_conditions, *query.conditions]
            }.values()),
        )
        known_queries.append(StructuredQuery(**data))
    known_queries = list({
        stable_id("premise", query.model_dump(mode="json")): query for query in known_queries
    }.values())

    def in_scope_fields(
        assertion: Assertion,
        allowed_conditions: list[AssertionCondition],
        valid_at: DatePoint | None,
    ) -> bool:
        if not {item.model_dump_json() for item in assertion.conditions} <= {
            item.model_dump_json() for item in allowed_conditions
        }:
            return False
        if valid_at is not None:
            return assertion.is_valid_at(valid_at) is True
        return assertion.validity.kind != "interval"

    direct_results = [query_assertions(kg, **query.model_dump()) for query in known_queries]
    direct_ids = {
        assertion.id
        for result in direct_results
        for assertion in [*result.positive_assertions, *result.negative_assertions]
    }
    related_entities = set(entity_ids or ())
    for query in known_queries:
        related_entities.add(query.subject)
        if isinstance(query.object, EntityValue):
            related_entities.add(query.object.entity_id)
    for derivation in rule_derivations or ():
        related_entities.add(derivation.subject)

    direct_assertions: dict[str, Assertion] = {}
    neighbor_assertions: dict[str, Assertion] = {}
    assertion_scopes: dict[str, tuple[datetime | None, DatePoint | None]] = {}
    for query in known_queries:
        for assertion in kg.assertions_as_known_at(query.known_at):
            if not in_scope_fields(assertion, query.conditions, query.valid_at):
                continue
            if assertion.id in direct_ids:
                direct_assertions[assertion.id] = assertion
                assertion_scopes.setdefault(assertion.id, (query.known_at, query.valid_at))
            object_entity = assertion.object.entity_id if isinstance(assertion.object, EntityValue) else None
            if assertion.subject in related_entities or object_entity in related_entities:
                neighbor_assertions[assertion.id] = assertion
                assertion_scopes.setdefault(assertion.id, (query.known_at, query.valid_at))
    if not known_queries and related_entities:
        for assertion in kg.assertions_as_known_at(scope.known_at):
            if not in_scope_fields(assertion, scope_conditions, scope.valid_at):
                continue
            object_entity = assertion.object.entity_id if isinstance(assertion.object, EntityValue) else None
            if assertion.subject in related_entities or object_entity in related_entities:
                neighbor_assertions[assertion.id] = assertion
                assertion_scopes.setdefault(assertion.id, (scope.known_at, scope.valid_at))

    direct_sorted = sorted(direct_assertions.values(), key=lambda item: item.id)
    neighbors_sorted = sorted(neighbor_assertions.values(), key=lambda item: item.id)
    ordered_candidates = list({item.id: item for item in [*direct_sorted, *neighbors_sorted]}.values())
    selected = ordered_candidates[:max_assertions]
    evidence_ids_by_assertion: dict[str, str] = {}
    evidence_items: list[ContextEvidence] = []
    kg_evidence = {item.id: item for item in kg.evidence}
    for assertion in selected:
        evidence_id = stable_id("evidence", {"context": context_id, "assertion": assertion.id})
        evidence_ids_by_assertion[assertion.id] = evidence_id
        known_at_val, valid_at_val = assertion_scopes[assertion.id]
        evidence_items.append(ContextEvidence(
            id=evidence_id,
            kind="accepted_assertion" if assertion.polarity == "positive" else "counterevidence",
            assertion_id=assertion.id,
            source_ids=list(dict.fromkeys(
                kg_evidence[item].source_version_id
                for item in assertion.evidence_ids if item in kg_evidence
            )),
            evidence_reference_ids=assertion.evidence_ids,
            truth_status="confirmed" if assertion.polarity == "positive" else "refuted",
            conditions=assertion.conditions,
            known_at=known_at_val,
            valid_at=valid_at_val,
            location=scope.location,
        ))

    all_queries = list(known_queries)
    direct_query_ids = {stable_id("premise", query.model_dump(mode="json")) for query in known_queries}
    for assertion in selected:
        if assertion.id in direct_ids:
            continue
        known_at_val, valid_at_val = assertion_scopes[assertion.id]
        neighbor_query = StructuredQuery(
            subject=assertion.subject,
            predicate=assertion.predicate,
            object=assertion.object,
            conditions=assertion.conditions,
            known_at=known_at_val,
            valid_at=valid_at_val,
        )
        neighbor_id = stable_id("premise", neighbor_query.model_dump(mode="json"))
        if neighbor_id not in direct_query_ids:
            direct_query_ids.add(neighbor_id)
            all_queries.append(neighbor_query)

    premises: list[PremiseEntry] = []
    gaps: list[ContextGap] = []
    analysis_status: AnalysisStatus = "complete"
    has_scope_filter = any([
        scope.known_at is not None,
        scope.valid_at is not None,
        scope.location is not None,
        bool(scope.conditions),
    ])

    for derivation in rule_derivations or ():
        premise_id = stable_id("premise", {"rule_derivation": derivation.model_dump(mode="json")})
        matched_ids = [
            aid for aid in derivation.assertion_ids if aid in evidence_ids_by_assertion
        ]
        if derivation.truth_status == "confirmed":
            kind: PremiseKind = "derived"
            statement = (
                f"{derivation.subject} {derivation.predicate} (via rule {derivation.rule_id})"
                if derivation.rule_id
                else f"{derivation.subject} {derivation.predicate}"
            )
        elif derivation.truth_status == "refuted":
            kind = "counterevidence" if matched_ids else "derived"
            statement = f"{derivation.subject} {derivation.predicate}"
        elif derivation.truth_status == "conflicted":
            analysis_status = "conflicted"
            kind = "counterevidence" if matched_ids else "unknown"
            statement = f"{derivation.subject} {derivation.predicate}"
        else:
            analysis_status = "incomplete" if analysis_status != "conflicted" else analysis_status
            kind = "unknown"
            statement = (
                f"{derivation.subject} {derivation.predicate} (blocked by {derivation.ab_marker})"
                if derivation.ab_marker
                else f"{derivation.subject} {derivation.predicate}"
            )
            gap_reason = "scope_mismatch" if has_scope_filter and not derivation.ab_marker else "unknown"
            gaps.append(ContextGap(
                id=stable_id("gap", premise_id),
                description=derivation.reason,
                premise_id=premise_id,
                reason=gap_reason,
            ))
        premises.append(PremiseEntry(
            id=premise_id,
            statement=statement,
            kind=kind,
            status=derivation.truth_status,
            evidence_ids=[evidence_ids_by_assertion[item] for item in matched_ids],
            conditions=scope_conditions,
        ))

    for query in all_queries:
        result = query_assertions(kg, **query.model_dump())
        premise_id = stable_id("premise", query.model_dump(mode="json"))
        relevant = [*result.positive_assertions, *result.negative_assertions]
        matched_ids = [item.id for item in relevant if item.id in evidence_ids_by_assertion]
        premise_status: PremiseStatus = result.truth_status
        if result.truth_status == "conflicted":
            analysis_status = "conflicted"
        elif result.truth_status == "unknown":
            analysis_status = "incomplete" if analysis_status != "conflicted" else analysis_status
            gaps.append(ContextGap(
                id=stable_id("gap", premise_id),
                description=f"No supporting evidence found for {query.subject} {query.predicate}.",
                premise_id=premise_id,
                reason="missing_evidence",
            ))
        if relevant and len(matched_ids) < len(relevant):
            analysis_status = "incomplete" if analysis_status != "conflicted" else analysis_status
            gaps.append(ContextGap(
                id=stable_id("gap", {"premise": premise_id, "reason": "budget"}),
                description="Evidence omitted because the workspace assertion budget was reached.",
                premise_id=premise_id,
                reason="missing_evidence",
            ))
        premises.append(PremiseEntry(
            id=premise_id,
            statement=f"{query.subject} {query.predicate}",
            kind=(
                "accepted_assertion" if result.truth_status == "confirmed"
                else "counterevidence" if result.truth_status in {"refuted", "conflicted"} and matched_ids
                else "unknown"
            ),
            status=premise_status,
            evidence_ids=[evidence_ids_by_assertion[item] for item in matched_ids],
            conditions=query.conditions,
        ))

    for statement in ungrounded_premises or []:
        if not statement.strip():
            raise ValueError("ungrounded premise descriptions must not be empty")
        premise_id = stable_id("premise", {"ungrounded": statement})
        premises.append(PremiseEntry(
            id=premise_id, statement=statement, kind="unknown", status="ungrounded"
        ))
        gaps.append(ContextGap(
            id=stable_id("gap", premise_id),
            description=f"Could not ground premise: {statement}",
            premise_id=premise_id,
            reason="ungrounded",
        ))
        analysis_status = "blocked"

    return ContextWorkspace(
        id=context_id,
        question=question,
        kg_version=kg_version,
        scope=scope,
        entity_ids=sorted(related_entities),
        premises=premises,
        evidence=evidence_items,
        gaps=gaps,
        analysis_status=analysis_status,
    )


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Context Workspace report")
    subparsers = parser.add_subparsers(dest="command", required=True)
    report = subparsers.add_parser("report", help="print a stored workspace snapshot as JSON")
    report.add_argument("context_id")
    report.add_argument("fingerprint")
    args = parser.parse_args()
    workspace = WorkspaceStore(default_workspace_dir()).load(args.context_id, args.fingerprint)
    print(json.dumps(context_report(workspace, fingerprint=args.fingerprint), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

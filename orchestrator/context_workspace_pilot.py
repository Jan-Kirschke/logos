"""Two-run offline check for reproducible workspace snapshots."""

from __future__ import annotations

import json
from pathlib import Path

from m3.loader import load_kg
from m3.query import StructuredQuery

from .context_workspace import (
    ContextEvidence,
    ContextWorkspace,
    WorkspaceStore,
    build_context_workspace,
    stable_id,
)

ROOT = Path(__file__).resolve().parent.parent


def run_context_pilot(
    *, project_root: Path = ROOT, output_dir: Path | None = None
) -> dict[str, object]:
    """Persist/replay two local snapshots while leaving the canonical KG untouched."""
    output_dir = output_dir or project_root / "build" / "context-workspace-pilot"
    store = WorkspaceStore(output_dir / "snapshots")
    kg = load_kg(project_root)
    before = kg.model_dump(mode="json")
    workspace = build_context_workspace(
        kg,
        "Hat die Honigbiene Flügel?",
        [StructuredQuery(subject="honeybee", predicate="flight_ability")],
        entity_ids=["honeybee"],
    )
    first = store.save(workspace)
    first_replay = store.save(workspace)

    premise = workspace.premises[0]
    candidate = ContextEvidence(
        id=stable_id("evidence", {"context": workspace.id, "candidate": "offline_fixture"}),
        kind="candidate",
        premise_id=premise.id,
        source_ids=["offline_fixture_source"],
        truth_status="unknown",
    )
    updated_premise = premise.model_copy(
        update={"kind": "candidate", "evidence_ids": [candidate.id]}
    )
    second_workspace = ContextWorkspace.model_validate(workspace.model_dump() | {
        "premises": [updated_premise, *workspace.premises[1:]],
        "evidence": [*workspace.evidence, candidate],
    })
    second = store.save(second_workspace)
    replayed_second = store.load(second_workspace.id, second.fingerprint)
    second_replay = store.save(replayed_second)
    after = load_kg(project_root).model_dump(mode="json")

    report: dict[str, object] = {
        "status": "complete",
        "context_id_stable": workspace.id == second_workspace.id,
        "first_fingerprint_stable": first.fingerprint == first_replay.fingerprint,
        "second_fingerprint_stable": second.fingerprint == second_replay.fingerprint,
        "new_evidence_reused": candidate.id in {
            item.id for item in replayed_second.evidence
        },
        "new_evidence_is_temporary": candidate.id not in {
            item for assertion in kg.assertions for item in assertion.evidence_ids
        },
        "global_kg_mutations": 0 if before == after else 1,
        "snapshots": [first.fingerprint, second.fingerprint],
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    print(json.dumps(run_context_pilot(), ensure_ascii=False, indent=2))

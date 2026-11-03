"""Generate the self-contained Logos dashboard (data + HTML).

Runs the pipeline over the shared cases (``dashboard.cases``) fully offline
(``investigate=False`` -- no Serper/OpenAI, no auto rebuild+retrain), reads
the taxonomy straight off the loaded KG, and -- when the ``lnn`` extra
(torch) is installed -- trains the consistency classifier and collects its
P(consistent)/sigma landscape. Everything is embedded into one HTML file
with a provenance banner (KG hash + timestamp + regen command), so the page
is an honest, portable snapshot.

Run as:  uv run python -m dashboard.build
Outputs: build/dashboard.html, build/dashboard_data.json
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from m3.loader import load_kg
from m3.runtime import published_version
from m3.schema import KnowledgeGraph

from .cases import CASES

REGEN_COMMAND = "uv run python -m dashboard.build"


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Data collection
# ---------------------------------------------------------------------------

def _kg_hash(kg: KnowledgeGraph) -> str:
    """Short content hash over the complete serialized KG."""
    payload = json.dumps(kg.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def collect_meta(kg: KnowledgeGraph, lnn_available: bool) -> dict[str, Any]:
    return {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "kg_hash": _kg_hash(kg),
        "regen_command": REGEN_COMMAND,
        "lnn_available": lnn_available,
        "counts": {
            "concepts": len(kg.concepts),
            "properties": len(kg.properties),
            "entities": len(kg.entities),
            "rules": len(kg.rules),
            "sources": len(kg.sources),
            "source_versions": len(kg.source_versions),
            "evidence": len(kg.evidence),
            "assertions": len(kg.assertions),
            "revisions": len(kg.revisions),
        },
    }


def collect_traces(cases: list) -> list[dict[str, Any]]:
    """Run every case through the orchestrator offline and capture its trace."""
    from orchestrator.pipeline import Orchestrator

    orc = Orchestrator()
    out: list[dict[str, Any]] = []
    for case in cases:
        ans = orc.ask(case.question, investigate=False)
        v = ans.verdict
        actual_status = v.truth_status or (
            "ungrounded" if v.flag == "ungrounded" else None
        )
        matched = actual_status == case.expected_truth_status
        out.append({
            "question": case.question,
            "domain": case.domain,
            "note": case.note,
            "expected_truth_status": case.expected_truth_status,
            "truth_status": actual_status,
            "holds": v.holds,
            "origin": v.origin,
            "matched": matched,
            "flag": v.flag,
            "parsed_entity": ans.parsed_entity,
            "parsed_predicate": ans.parsed_predicate,
            "clingo_reason": v.clingo_reason,
            "human_answer": v.human_answer,
            "lnn": (
                None if v.lnn_consistency is None
                else {"p": v.lnn_consistency, "sigma": v.lnn_uncertainty}
            ),
            "events": [
                {
                    "step": ev.step,
                    "summary": ev.summary,
                    "ok": ev.ok,
                    "duration_ms": round(ev.duration_ms, 2),
                    "detail": ev.detail,
                }
                for ev in ans.trace.events
            ],
        })
    return out


def collect_taxonomy(kg: KnowledgeGraph) -> dict[str, Any]:
    """Concept DAG + rule annotations + entities-per-concept for drill-down."""
    # entities grouped by their direct concept
    ents_by_concept: dict[str, list[dict[str, Any]]] = {cid: [] for cid in kg.concepts}
    for eid, e in sorted(kg.entities.items()):
        entity = {"id": eid, "labels": e.labels, "abnormalFor": e.abnormalFor}
        for type_id in e.all_types:
            ents_by_concept.setdefault(type_id, []).append(entity)

    children: dict[str, list[str]] = {cid: [] for cid in kg.concepts}
    for cid, c in kg.concepts.items():
        for parent in c.subClassOf:
            children.setdefault(parent, []).append(cid)

    # transitive entity counts (direct + all descendant concepts)
    def subtree_count(cid: str, seen: set[str]) -> int:
        if cid in seen:
            return 0
        seen.add(cid)
        total = len(ents_by_concept.get(cid, []))
        for ch in children.get(cid, []):
            total += subtree_count(ch, seen)
        return total

    concepts: dict[str, Any] = {}
    for cid, c in kg.concepts.items():
        concepts[cid] = {
            "label": c.label,
            "parents": c.subClassOf,
            "children": sorted(children.get(cid, [])),
            "description": c.description,
            "direct_entities": len(ents_by_concept.get(cid, [])),
            "subtree_entities": subtree_count(cid, set()),
            "is_root": not c.subClassOf,
        }

    rules = []
    for rid, r in sorted(kg.rules.items()):
        exceptions = sorted(
            eid for eid, e in kg.entities.items() if rid in e.abnormalFor
        )
        rules.append({
            "id": rid,
            "antecedent_concept": r.antecedent_concept,
            "consequent_predicate": r.consequent_predicate,
            "ab_marker": r.ab_marker,
            "description": r.description,
            "exceptions": exceptions,
        })

    return {
        "concepts": concepts,
        "roots": sorted(cid for cid, c in kg.concepts.items() if not c.subClassOf),
        "rules": rules,
        "entities_by_concept": ents_by_concept,
    }


def collect_lnn(project_root: Path) -> dict[str, Any]:
    """Train the LNN and map its P(consistent)/sigma landscape.

    Graceful degrade: if the ``lnn`` extra (torch/ncps) is not installed,
    return {available: False} and let the page render a clear notice.
    """
    try:
        from lnn.inference import predict
        from lnn.train import train
    except Exception as exc:  # torch / ncps missing
        return {"available": False, "reason": f"{type(exc).__name__}: {exc}"}

    model, _dataset, samples, outcome = train(project_root)

    scatter: list[dict[str, Any]] = []
    for s in samples:
        try:
            p, sigma = predict(project_root, model, s.entity, s.predicate)
        except Exception:
            continue
        label = int(s.label)
        scatter.append({
            "entity": s.entity,
            "predicate": s.predicate,
            "kind": s.kind.value,
            "label": label,
            "p": round(float(p), 4),
            "sigma": round(float(sigma), 4),
            "agree": (p >= 0.5) == (label == 1),
        })

    return {
        "available": True,
        "final_loss": round(outcome.final_loss, 4),
        "final_train_accuracy": round(outcome.final_train_accuracy, 4),
        "accuracy_by_kind": {k: round(v, 4) for k, v in outcome.accuracy_by_kind.items()},
        "accuracy_by_label": {str(k): round(v, 4) for k, v in outcome.accuracy_by_label.items()},
        "loss_history": [round(x, 4) for x in outcome.loss_history],
        "scatter": scatter,
    }


def build_data(project_root: Path, *, with_lnn: bool = True) -> dict[str, Any]:
    published_version(project_root)
    kg = load_kg(project_root)
    print(f"Collecting traces over {len(CASES)} cases (offline)...")
    traces = collect_traces(CASES)
    n_matched = sum(1 for t in traces if t["matched"])
    print(f"  {n_matched}/{len(traces)} cases matched the expected truth status")

    print("Collecting taxonomy...")
    taxonomy = collect_taxonomy(kg)

    lnn: dict[str, Any]
    if with_lnn:
        print("Training LNN + mapping uncertainty (this trains torch; ~1-2 min)...")
        lnn = collect_lnn(project_root)
        if lnn.get("available"):
            print(f"  scatter points: {len(lnn['scatter'])}, final loss {lnn['final_loss']}")
        else:
            print(f"  LNN unavailable -> graceful degrade ({lnn.get('reason')})")
    else:
        lnn = {"available": False, "reason": "disabled via --no-lnn"}

    return {
        "meta": collect_meta(kg, bool(lnn.get("available"))),
        "test_summary": {"matched": n_matched, "total": len(traces)},
        "traces": traces,
        "taxonomy": taxonomy,
        "lnn": lnn,
    }


# ---------------------------------------------------------------------------
# Rendering (see dashboard/template.py)
# ---------------------------------------------------------------------------

def render_html(data: dict[str, Any], *, standalone: bool) -> str:
    from .template import render
    return render(data, standalone=standalone)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    with_lnn = "--no-lnn" not in argv
    project_root = _project_root()

    if not (project_root / "build" / "program.lp").exists():
        print("Build artifacts missing; run `uv run python -m m3.build` first.")
        return 1

    data = build_data(project_root, with_lnn=with_lnn)

    build_dir = project_root / "build"
    build_dir.mkdir(exist_ok=True)

    data_path = build_dir / "dashboard_data.json"
    data_path.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"Wrote {data_path}")

    html_path = build_dir / "dashboard.html"
    html_path.write_text(render_html(data, standalone=True), encoding="utf-8")
    print(f"Wrote {html_path}")

    # An Artifact-ready fragment (no <!doctype>/<html>/<head>/<body>) for
    # publishing via the Artifact tool.
    frag_path = build_dir / "dashboard_artifact.html"
    frag_path.write_text(render_html(data, standalone=False), encoding="utf-8")
    print(f"Wrote {frag_path}")

    print()
    print(f"Open {html_path} in a browser, or publish {frag_path} as an Artifact.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

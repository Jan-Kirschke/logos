"""Offline loader and evaluator for the curated grounding benchmark."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from m1.grounder import Grounder, GrounderConfig
from m1.ir import GroundedTerm
from m3.loader import load_kg
from m3.runtime import published_version
from m3.schema import KnowledgeGraph

_NODE_MAPS = {
    "concept": "concepts",
    "entity": "entities",
    "property": "properties",
    "defeasible_rule": "rules",
}
_QID = re.compile(r"Q[1-9][0-9]*$")


@dataclass(frozen=True)
class BenchmarkDataset:
    manifest: dict[str, Any]
    cases: list[dict[str, Any]]


def _fail(case_id: str, field: str, message: str) -> None:
    raise ValueError(f"{case_id}: {field}: {message}")


def _nonempty_string(case: dict[str, Any], field: str, case_id: str) -> str:
    value = case.get(field)
    if not isinstance(value, str) or not value.strip():
        _fail(case_id, field, "muss ein nichtleerer String sein")
    return value


def _node_exists(kg: KnowledgeGraph, node_type: str, node_id: str) -> bool:
    node_map = _NODE_MAPS.get(node_type)
    return node_map is not None and node_id in getattr(kg, node_map)


def load_dataset(dataset_dir: Path, kg: KnowledgeGraph) -> BenchmarkDataset:
    """Load and validate all cases without resolving any external source URL."""
    manifest_path = dataset_dir / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{manifest_path}: Manifest kann nicht gelesen werden: {exc}") from exc
    if not isinstance(manifest, dict):
        raise ValueError(f"{manifest_path}: Manifest muss ein JSON-Objekt sein")

    for field in ("dataset_id", "version", "source", "source_retrieved_at"):
        _nonempty_string(manifest, field, "manifest")
    cases_file = _nonempty_string(manifest, "cases_file", "manifest")
    if Path(cases_file).name != cases_file:
        _fail("manifest", "cases_file", "muss eine Datei im Dataset-Verzeichnis bezeichnen")
    expected_count = manifest.get("case_count")
    expected_qids = manifest.get("source_qid_count")
    if type(expected_count) is not int or expected_count < 1:
        _fail("manifest", "case_count", "muss eine positive Ganzzahl sein")
    if type(expected_qids) is not int or expected_qids < 1:
        _fail("manifest", "source_qid_count", "muss eine positive Ganzzahl sein")

    cases_path = dataset_dir / cases_file
    cases: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    source_qids: set[str] = set()
    try:
        lines = cases_path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise ValueError(f"{cases_path}: Falldatei kann nicht gelesen werden: {exc}") from exc

    for line_number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            case = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{cases_path}:{line_number}: ungültiges JSON: {exc.msg}") from exc
        if not isinstance(case, dict):
            raise ValueError(f"{cases_path}:{line_number}: Fall muss ein JSON-Objekt sein")

        case_id = _nonempty_string(case, "case_id", f"Zeile {line_number}")
        if case_id in seen_ids:
            _fail(case_id, "case_id", "doppelte Fall-ID")
        seen_ids.add(case_id)
        _nonempty_string(case, "category", case_id)
        _nonempty_string(case, "surface", case_id)

        context = case.get("context")
        if not isinstance(context, list):
            _fail(case_id, "context", "muss eine Liste sein")
        for index, node in enumerate(context):
            field = f"context[{index}]"
            if not isinstance(node, dict):
                _fail(case_id, field, "muss node_id und node_type enthalten")
            node_id = _nonempty_string(node, "node_id", f"{case_id}.{field}")
            node_type = _nonempty_string(node, "node_type", f"{case_id}.{field}")
            if node_type not in _NODE_MAPS:
                _fail(case_id, f"{field}.node_type", f"unbekannter Typ {node_type!r}")
            if not _node_exists(kg, node_type, node_id):
                _fail(case_id, f"{field}.node_id", f"unbekannte KG-ID {node_id!r}")

        expected_id = case.get("expected_node_id")
        expected_type = case.get("expected_node_type")
        if expected_id is None:
            if expected_type is not None:
                _fail(case_id, "expected_node_type", "muss bei erwarteter Abstention null sein")
        else:
            if not isinstance(expected_id, str) or not expected_id.strip():
                _fail(case_id, "expected_node_id", "muss null oder ein nichtleerer String sein")
            if not isinstance(expected_type, str) or expected_type not in _NODE_MAPS:
                _fail(case_id, "expected_node_type", "muss einen bekannten KG-Knotentyp enthalten")
            if not _node_exists(kg, expected_type, expected_id):
                _fail(case_id, "expected_node_id", f"unbekannte KG-ID {expected_id!r}")

        sources = case.get("source_refs")
        if not isinstance(sources, list) or not sources:
            _fail(case_id, "source_refs", "mindestens eine Quellenreferenz ist erforderlich")
        for index, source in enumerate(sources):
            field = f"source_refs[{index}]"
            if not isinstance(source, dict):
                _fail(case_id, field, "muss qid, label und url enthalten")
            qid = _nonempty_string(source, "qid", f"{case_id}.{field}")
            _nonempty_string(source, "label", f"{case_id}.{field}")
            url = _nonempty_string(source, "url", f"{case_id}.{field}")
            if not _QID.fullmatch(qid):
                _fail(case_id, f"{field}.qid", f"ungültige Wikidata-QID {qid!r}")
            if url != f"https://www.wikidata.org/wiki/{qid}":
                _fail(case_id, f"{field}.url", "muss zur angegebenen Wikidata-QID passen")
            source_qids.add(qid)

        kg_source_refs = case.get("kg_source_refs", [])
        if not isinstance(kg_source_refs, list):
            _fail(case_id, "kg_source_refs", "muss eine Liste lokaler Quellen-IDs sein")
        for index, source_id in enumerate(kg_source_refs):
            field = f"kg_source_refs[{index}]"
            if not isinstance(source_id, str) or not source_id.strip():
                _fail(case_id, field, "muss eine nichtleere Quellen-ID sein")
            if source_id not in kg.sources:
                _fail(case_id, field, f"unbekannte lokale KG-Quellen-ID {source_id!r}")

        cases.append(case)

    if len(cases) != expected_count:
        _fail("manifest", "case_count", f"erwartet {expected_count}, gefunden {len(cases)}")
    if len(source_qids) != expected_qids:
        _fail(
            "manifest",
            "source_qid_count",
            f"erwartet {expected_qids}, gefunden {len(source_qids)}",
        )
    return BenchmarkDataset(manifest=manifest, cases=cases)


def _outcome(case: dict[str, Any], result: GroundedTerm) -> str:
    expected_id = case["expected_node_id"]
    expected_type = case["expected_node_type"]
    if result.symbol_id is None:
        return "correct_abstention" if expected_id is None else "missed_grounding"
    if result.symbol_id == expected_id and result.node_type == expected_type:
        return "correct_grounding"
    return "false_grounding"


def _ratio(numerator: int, denominator: int) -> dict[str, int | float | None]:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "value": round(numerator / denominator, 6) if denominator else None,
    }


def score_policy(
    cases: list[dict[str, Any]],
    results: list[GroundedTerm],
    *,
    top_k: int,
) -> dict[str, Any]:
    """Score one policy and retain each decision for the later report."""
    if len(cases) != len(results):
        raise ValueError(f"Fallzahl {len(cases)} stimmt nicht mit Ergebniszahl {len(results)} überein")

    decisions: list[dict[str, Any]] = []
    counts = {
        "correct_grounding": 0,
        "false_grounding": 0,
        "missed_grounding": 0,
        "correct_abstention": 0,
    }
    positive_count = sum(case["expected_node_id"] is not None for case in cases)
    expected_abstentions = len(cases) - positive_count
    grounded_positive = 0
    candidate_hits = 0
    grounded_decisions = 0

    for case, result in zip(cases, results, strict=True):
        outcome = _outcome(case, result)
        counts[outcome] += 1
        if result.symbol_id is not None:
            grounded_decisions += 1
        if case["expected_node_id"] is not None:
            if result.symbol_id is not None:
                grounded_positive += 1
            expected = (case["expected_node_id"], case["expected_node_type"])
            if (result.symbol_id, result.node_type) == expected or any(
                (candidate.node_id, candidate.node_type) == expected
                for candidate in result.candidates[:top_k]
            ):
                candidate_hits += 1

        decisions.append(
            {
                "case_id": case["case_id"],
                "category": case["category"],
                "surface": case["surface"],
                "expected_node_id": case["expected_node_id"],
                "expected_node_type": case["expected_node_type"],
                "actual_node_id": result.symbol_id,
                "actual_node_type": result.node_type,
                "outcome": outcome,
                "confidence": result.confidence,
                "candidates": [candidate.model_dump() for candidate in result.candidates],
                "graph_evidence": [edge.model_dump() for edge in result.graph_evidence],
                "source_refs": case["source_refs"],
                "kg_source_refs": case.get("kg_source_refs", []),
            }
        )

    return {
        "metrics": {
            "total_cases": len(cases),
            "positive_gold_cases": positive_count,
            "expected_abstention_cases": expected_abstentions,
            "correct_groundings": counts["correct_grounding"],
            "false_groundings": counts["false_grounding"],
            "missed_groundings": counts["missed_grounding"],
            "correct_abstentions": counts["correct_abstention"],
            "precision": _ratio(counts["correct_grounding"], grounded_decisions),
            "false_grounding_rate": _ratio(counts["false_grounding"], grounded_decisions),
            "coverage": _ratio(grounded_positive, positive_count),
            "correct_abstention_rate": _ratio(counts["correct_abstention"], expected_abstentions),
            "candidate_recall_at_k": _ratio(candidate_hits, positive_count),
        },
        "decisions": decisions,
    }


def evaluate_dataset(
    dataset: BenchmarkDataset,
    grounder: Grounder,
    *,
    top_k: int = 5,
) -> dict[str, Any]:
    """Run paired no-context and graph-context decisions on the same cases."""
    if top_k < 1:
        raise ValueError("top_k muss mindestens 1 sein")
    config = GrounderConfig(top_k=top_k)
    without_context: list[GroundedTerm] = []
    with_context: list[GroundedTerm] = []
    for case in dataset.cases:
        without_context.append(grounder.ground(case["surface"], config))
        with_context.append(
            grounder.ground(case["surface"], config, context=case["context"])
        )

    no_graph = score_policy(dataset.cases, without_context, top_k=top_k)
    graph = score_policy(dataset.cases, with_context, top_k=top_k)
    no_graph_by_id = {decision["case_id"]: decision for decision in no_graph["decisions"]}
    graph_by_id = {decision["case_id"]: decision for decision in graph["decisions"]}
    comparisons = []
    for case in dataset.cases:
        before = no_graph_by_id[case["case_id"]]
        after = graph_by_id[case["case_id"]]
        before_correct = before["outcome"] in {"correct_grounding", "correct_abstention"}
        after_correct = after["outcome"] in {"correct_grounding", "correct_abstention"}
        change = (
            "improved"
            if after_correct and not before_correct
            else "regressed"
            if before_correct and not after_correct
            else "unchanged"
        )
        comparisons.append(
            {
                "case_id": case["case_id"],
                "without_context": before["outcome"],
                "with_context": after["outcome"],
                "change": change,
            }
        )

    return {
        "top_k": top_k,
        "policies": {
            "without_context": no_graph,
            "with_context": graph,
        },
        "comparison": {
            "improved": sum(item["change"] == "improved" for item in comparisons),
            "regressed": sum(item["change"] == "regressed" for item in comparisons),
            "unchanged": sum(item["change"] == "unchanged" for item in comparisons),
            "cases": comparisons,
        },
    }


def _sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    files = sorted(path.rglob("*")) if path.is_dir() else [path]
    for file_path in files:
        if not file_path.is_file():
            continue
        digest.update(file_path.relative_to(path).as_posix().encode("utf-8") if path.is_dir() else file_path.name.encode("utf-8"))
        with file_path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def build_report(
    dataset: BenchmarkDataset,
    evaluation: dict[str, Any],
    kg: KnowledgeGraph,
    project_root: Path,
) -> dict[str, Any]:
    """Attach reproducibility metadata and collect errors from full results."""
    from m3.embed import EMBEDDING_MODEL

    index_path = project_root / "build" / "kg.lance"
    kg_bytes = json.dumps(kg.model_dump(mode="json"), sort_keys=True, ensure_ascii=False).encode("utf-8")
    errors = []
    for policy_name, policy in evaluation["policies"].items():
        errors.extend(
            {"policy": policy_name, **decision}
            for decision in policy["decisions"]
            if decision["outcome"] not in {"correct_grounding", "correct_abstention"}
        )
    errors.sort(key=lambda error: (error["outcome"], error["case_id"], error["policy"]))

    return {
        "status": "complete",
        "evaluated_at": datetime.now(UTC).isoformat(),
        "dataset": dataset.manifest,
        "domain": dataset.manifest.get("domain", "unspecified"),
        "configuration": {
            "top_k": evaluation["top_k"],
            "min_confidence": GrounderConfig().min_confidence,
            "margin": GrounderConfig().margin,
        },
        "model": {"embedding_model": EMBEDDING_MODEL},
        "knowledge_graph": {
            "sha256": hashlib.sha256(kg_bytes).hexdigest(),
            "concepts": len(kg.concepts),
            "entities": len(kg.entities),
            "properties": len(kg.properties),
            "rules": len(kg.rules),
        },
        "vector_index": {
            "path": index_path.relative_to(project_root).as_posix(),
            "sha256": _sha256_path(index_path) if index_path.exists() else None,
        },
        "policies": evaluation["policies"],
        "comparison": evaluation["comparison"],
        "errors": errors,
        "known_limitations": dataset.manifest.get(
            "known_limitations",
            [
                "Der Korpus ist ein kleiner Pilot und nicht repräsentativ für seine gesamte Domäne.",
                "Wikidata-QIDs belegen externe Item-Referenzen; Gold-Ziel-IDs wurden gegen den lokalen KG geprüft.",
                "Fehlende lokale Kanten bedeuten offene Evidenz, nicht fachliche Negation.",
                "Semantische Property-Kandidaten ohne typisierte Graphkante können sicher abgelehnt werden.",
            ],
        ),
    }


def _csv_rows(report: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for policy_name, policy in report["policies"].items():
        for decision in policy["decisions"]:
            rows.append(
                {
                    "case_id": decision["case_id"],
                    "policy": policy_name,
                    "category": decision["category"],
                    "surface": decision["surface"],
                    "expected_node_id": decision["expected_node_id"] or "",
                    "expected_node_type": decision["expected_node_type"] or "",
                    "actual_node_id": decision["actual_node_id"] or "",
                    "actual_node_type": decision["actual_node_type"] or "",
                    "outcome": decision["outcome"],
                    "confidence": decision["confidence"],
                    "candidates": json.dumps(decision["candidates"], ensure_ascii=False, separators=(",", ":")),
                    "graph_evidence": json.dumps(decision["graph_evidence"], ensure_ascii=False, separators=(",", ":")),
                    "source_refs": json.dumps(decision["source_refs"], ensure_ascii=False, separators=(",", ":")),
                    "kg_source_refs": json.dumps(decision["kg_source_refs"], ensure_ascii=False, separators=(",", ":")),
                }
            )
    return rows


def run_benchmark(
    project_root: Path,
    dataset_dir: Path,
    output_dir: Path,
    *,
    top_k: int = 5,
) -> dict[str, Any]:
    """Validate first, then evaluate and write reports only after success."""
    published_version(project_root)
    kg = load_kg(project_root)
    dataset = load_dataset(dataset_dir, kg)
    index_path = project_root / "build" / "kg.lance"
    if not index_path.exists():
        raise FileNotFoundError(
            f"LanceDB-Vektorindex fehlt: {index_path}. Erzeuge ihn mit `uv run python -m m3.build`."
        )
    grounder = Grounder(project_root)
    evaluation = evaluate_dataset(dataset, grounder, top_k=top_k)
    report = build_report(dataset, evaluation, kg, project_root)
    write_report(report, output_dir)
    return report


def main(argv: list[str] | None = None) -> int:
    project_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(
        description="Offline-Benchmark für Grounding mit und ohne lokalen KG-Kontext."
    )
    parser.add_argument("--project-root", type=Path, default=project_root)
    parser.add_argument("--dataset", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args(argv)

    root = args.project_root.resolve()
    dataset_dir = (args.dataset or root / "benchmarks" / "grounding" / "biology").resolve()
    output_dir = (args.output_dir or root / "build" / "grounding_benchmark").resolve()
    if not (root / "ontology").is_dir():
        print(f"KG-Projektverzeichnis fehlt oder ist ungültig: {root}", file=sys.stderr)
        return 2

    # Force local-only model lookup; a missing cached model fails rather than downloading.
    os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        report = run_benchmark(root, dataset_dir, output_dir, top_k=args.top_k)
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"Benchmark abgebrochen: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"Benchmark fehlgeschlagen: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    for policy, result in report["policies"].items():
        metrics = result["metrics"]
        print(
            f"{policy}: {metrics['correct_groundings']} korrekte Groundings, "
            f"{metrics['false_groundings']} falsche, "
            f"{metrics['correct_abstentions']} korrekte Abstentionen"
        )
    print(f"Reports: {output_dir}")
    return 0


def write_report(report: dict[str, Any], output_dir: Path) -> tuple[Path, Path]:
    """Write complete JSON and CSV reports; JSON is replaced last as marker."""
    if report.get("status") != "complete":
        raise ValueError("Es dürfen nur vollständig ausgewertete Reports geschrieben werden")
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "grounding-benchmark.json"
    csv_path = output_dir / "grounding-benchmark.csv"
    json_tmp = output_dir / ".grounding-benchmark.json.tmp"
    csv_tmp = output_dir / ".grounding-benchmark.csv.tmp"
    fields = [
        "case_id", "policy", "category", "surface", "expected_node_id",
        "expected_node_type", "actual_node_id", "actual_node_type", "outcome",
        "confidence", "candidates", "graph_evidence", "source_refs", "kg_source_refs",
    ]

    try:
        json_tmp.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        with csv_tmp.open("w", encoding="utf-8", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(_csv_rows(report))
        csv_tmp.replace(csv_path)
        json_tmp.replace(json_path)
    finally:
        json_tmp.unlink(missing_ok=True)
        csv_tmp.unlink(missing_ok=True)
    return json_path, csv_path


if __name__ == "__main__":
    raise SystemExit(main())

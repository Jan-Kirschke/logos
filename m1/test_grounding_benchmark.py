from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import pytest

from m1.grounding_benchmark import (
    BenchmarkDataset,
    build_report,
    evaluate_dataset,
    load_dataset,
    main,
    run_benchmark,
    score_policy,
    write_report,
)
from m1.ir import GroundedTerm, GroundingCandidate
from m3.loader import load_kg

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "benchmarks" / "grounding" / "biology"
MATERIALS_DATASET = ROOT / "benchmarks" / "grounding" / "materials"


def _cases(dataset_dir: Path = DATASET) -> tuple[dict, list[dict]]:
    manifest = json.loads((dataset_dir / "manifest.json").read_text(encoding="utf-8"))
    cases = [
        json.loads(line)
        for line in (dataset_dir / manifest["cases_file"]).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return manifest, cases


def test_biology_corpus_has_curated_cases_and_sources() -> None:
    manifest, cases = _cases()
    source_qids = {
        source["qid"]
        for case in cases
        for source in case["source_refs"]
    }

    assert manifest["case_count"] == len(cases) >= 50
    assert manifest["source_qid_count"] == len(source_qids) >= 20
    assert len({case["case_id"] for case in cases}) == len(cases)
    assert {
        "graph-supported",
        "missing-evidence",
        "exact-control",
        "label-collision",
        "equal-evidence",
        "semantic-candidate",
    } <= {case["category"] for case in cases}
    for case in cases:
        assert case["surface"].strip()
        assert case["source_refs"]
        for source in case["source_refs"]:
            assert re.fullmatch(r"Q[1-9][0-9]*", source["qid"])
            assert source["url"] == f"https://www.wikidata.org/wiki/{source['qid']}"


def test_biology_corpus_node_ids_exist_in_the_local_kg() -> None:
    _, cases = _cases()
    kg = load_kg(ROOT)
    node_maps = {
        "concept": kg.concepts,
        "entity": kg.entities,
        "property": kg.properties,
        "defeasible_rule": kg.rules,
    }

    for case in cases:
        for context in case["context"]:
            assert context["node_id"] in node_maps[context["node_type"]], case["case_id"]
        if case["expected_node_id"] is not None:
            assert case["expected_node_id"] in node_maps[case["expected_node_type"]], case["case_id"]


def test_materials_corpus_has_50_cases_and_28_wikidata_items() -> None:
    manifest, cases = _cases(MATERIALS_DATASET)
    qids = {source["qid"] for case in cases for source in case["source_refs"]}

    assert manifest["case_count"] == len(cases) == 50
    assert manifest["source_qid_count"] == len(qids) == 28
    assert len({case["case_id"] for case in cases}) == len(cases)
    assert {
        "element-label",
        "element-symbol",
        "rule-context",
        "exception-rule-identity",
        "property-context",
        "expected-abstention",
    } <= {case["category"] for case in cases}


def test_materials_corpus_validates_all_local_nodes_and_sources() -> None:
    dataset = load_dataset(MATERIALS_DATASET, load_kg(ROOT))
    rule_cases = [case for case in dataset.cases if case["expected_node_type"] == "defeasible_rule"]

    assert len(dataset.cases) == 50
    assert rule_cases
    assert all(case["kg_source_refs"] for case in rule_cases)
    assert any(case["expected_node_id"] is None for case in dataset.cases)


def _write_small_dataset(directory: Path, case: dict) -> None:
    directory.mkdir()
    manifest = {
        "dataset_id": "validation-test",
        "version": "0.0.1",
        "source": "Wikidata",
        "source_retrieved_at": "2026-10-17",
        "cases_file": "cases.jsonl",
        "case_count": 1,
        "source_qid_count": 1,
    }
    (directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (directory / "cases.jsonl").write_text(json.dumps(case), encoding="utf-8")


def test_loader_reports_missing_case_field(tmp_path: Path) -> None:
    _, cases = _cases()
    case = cases[0].copy()
    case.pop("surface")
    _write_small_dataset(tmp_path / "dataset", case)

    with pytest.raises(ValueError, match=r"bird-001: surface"):
        load_dataset(tmp_path / "dataset", load_kg(ROOT))


def test_loader_rejects_invalid_source_reference(tmp_path: Path) -> None:
    _, cases = _cases()
    case = cases[0].copy()
    case["source_refs"] = [cases[0]["source_refs"][0].copy()]
    case["source_refs"][0]["qid"] = "not-a-qid"
    _write_small_dataset(tmp_path / "dataset", case)

    with pytest.raises(ValueError, match=r"bird-001: source_refs\[0\]\.qid"):
        load_dataset(tmp_path / "dataset", load_kg(ROOT))


def test_loader_rejects_unknown_local_node(tmp_path: Path) -> None:
    _, cases = _cases()
    case = cases[0].copy()
    case["context"] = [cases[0]["context"][0].copy()]
    case["context"][0]["node_id"] = "not_in_kg"
    _write_small_dataset(tmp_path / "dataset", case)

    with pytest.raises(ValueError, match=r"bird-001: context\[0\]\.node_id"):
        load_dataset(tmp_path / "dataset", load_kg(ROOT))


def test_loader_accepts_known_local_source_reference(tmp_path: Path) -> None:
    _, cases = _cases()
    case = cases[0].copy()
    case["kg_source_refs"] = ["crc_handbook_chemistry"]
    dataset_dir = tmp_path / "dataset"
    _write_small_dataset(dataset_dir, case)

    dataset = load_dataset(dataset_dir, load_kg(ROOT))

    assert dataset.cases[0]["kg_source_refs"] == ["crc_handbook_chemistry"]


def test_loader_rejects_unknown_local_source_reference(tmp_path: Path) -> None:
    _, cases = _cases()
    case = cases[0].copy()
    case["kg_source_refs"] = ["missing_source"]
    dataset_dir = tmp_path / "dataset"
    _write_small_dataset(dataset_dir, case)

    with pytest.raises(ValueError, match=r"bird-001: kg_source_refs\[0\].*unbekannte lokale KG-Quellen-ID"):
        load_dataset(dataset_dir, load_kg(ROOT))


def test_loader_checks_full_manifest_counts() -> None:
    dataset = load_dataset(DATASET, load_kg(ROOT))
    assert dataset.manifest["case_count"] == len(dataset.cases) == 50


def test_score_policy_counts_groundings_abstentions_and_candidate_recall() -> None:
    cases = [
        {
            "case_id": "correct",
            "category": "test",
            "surface": "can fly",
            "expected_node_id": "birds_fly",
            "expected_node_type": "defeasible_rule",
            "source_refs": [],
        },
        {
            "case_id": "wrong-but-retrieved",
            "category": "test",
            "surface": "can fly",
            "expected_node_id": "birds_fly",
            "expected_node_type": "defeasible_rule",
            "source_refs": [],
        },
        {
            "case_id": "expected-abstention",
            "category": "test",
            "surface": "can fly",
            "expected_node_id": None,
            "expected_node_type": None,
            "source_refs": [],
        },
    ]
    results = [
        GroundedTerm(surface="can fly", symbol_id="birds_fly", node_type="defeasible_rule", confidence=1.0),
        GroundedTerm(
            surface="can fly",
            symbol_id="insects_can_fly",
            node_type="defeasible_rule",
            confidence=1.0,
            candidates=[GroundingCandidate(node_id="birds_fly", node_type="defeasible_rule", text="birds", distance=0.1)],
        ),
        GroundedTerm(surface="can fly", symbol_id=None, node_type=None, confidence=1.0),
    ]

    scored = score_policy(cases, results, top_k=5)
    metrics = scored["metrics"]

    assert metrics["precision"] == {"numerator": 1, "denominator": 2, "value": 0.5}
    assert metrics["coverage"] == {"numerator": 2, "denominator": 2, "value": 1.0}
    assert metrics["correct_abstention_rate"] == {
        "numerator": 1,
        "denominator": 1,
        "value": 1.0,
    }
    assert metrics["candidate_recall_at_k"]["numerator"] == 2
    assert metrics["false_groundings"] == 1


def test_evaluate_dataset_compares_paired_context_policies() -> None:
    case = {
        "case_id": "graph-corrects",
        "category": "test",
        "surface": "can fly",
        "context": [{"node_id": "emu_bird", "node_type": "entity"}],
        "expected_node_id": "birds_fly",
        "expected_node_type": "defeasible_rule",
        "source_refs": [],
    }
    abstention_case = {
        "case_id": "graph-abstains",
        "category": "test",
        "surface": "ambiguous",
        "context": [{"node_id": "mammal", "node_type": "concept"}],
        "expected_node_id": None,
        "expected_node_type": None,
        "source_refs": [],
    }

    class StubGrounder:
        def ground(self, surface, _config, context=None):
            if surface == "ambiguous":
                node_id = "birds_fly" if not context else None
            else:
                node_id = "birds_fly" if context else "insects_can_fly"
            return GroundedTerm(
                surface=surface,
                symbol_id=node_id,
                node_type="defeasible_rule" if node_id is not None else None,
                confidence=1.0,
            )

    dataset = BenchmarkDataset(manifest={}, cases=[case, abstention_case])
    result = evaluate_dataset(dataset, StubGrounder())

    assert result["comparison"]["improved"] == 2
    assert result["policies"]["without_context"]["decisions"][0]["outcome"] == "false_grounding"
    assert result["policies"]["with_context"]["decisions"][0]["outcome"] == "correct_grounding"
    assert result["policies"]["without_context"]["decisions"][1]["outcome"] == "false_grounding"
    assert result["policies"]["with_context"]["decisions"][1]["outcome"] == "correct_abstention"


def test_reports_keep_sources_and_escape_csv(tmp_path: Path) -> None:
    case = {
        "case_id": "quoted-surface",
        "category": "test",
        "surface": 'can fly, "maybe"',
        "context": [],
        "expected_node_id": "birds_fly",
        "expected_node_type": "defeasible_rule",
        "source_refs": [
            {"qid": "Q5113", "label": "bird", "url": "https://www.wikidata.org/wiki/Q5113"}
        ],
        "kg_source_refs": ["crc_handbook_chemistry"],
    }
    dataset = BenchmarkDataset(manifest={"version": "0.0.1"}, cases=[case])
    evaluation = evaluate_dataset(dataset, _CorrectGrounder())
    kg = load_kg(ROOT)
    index = tmp_path / "build" / "kg.lance"
    index.mkdir(parents=True)
    (index / "index.txt").write_text("fixture", encoding="utf-8")

    report = build_report(dataset, evaluation, kg, tmp_path)
    json_path, csv_path = write_report(report, tmp_path / "report")
    saved = json.loads(json_path.read_text(encoding="utf-8"))
    with csv_path.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))

    assert saved["status"] == "complete"
    decision = saved["policies"]["with_context"]["decisions"][0]
    assert decision["source_refs"] == case["source_refs"]
    assert decision["kg_source_refs"] == case["kg_source_refs"]
    assert rows[0]["surface"] == case["surface"]
    assert json.loads(rows[0]["source_refs"]) == case["source_refs"]
    assert json.loads(rows[0]["kg_source_refs"]) == case["kg_source_refs"]


def test_partial_report_is_not_written(tmp_path: Path) -> None:
    output_dir = tmp_path / "report"

    with pytest.raises(ValueError, match="vollständig ausgewertet"):
        write_report({"status": "running"}, output_dir)

    assert not output_dir.exists()


def test_validation_error_produces_no_report(tmp_path: Path) -> None:
    _, cases = _cases()
    invalid = cases[0].copy()
    invalid["context"] = [cases[0]["context"][0].copy()]
    invalid["context"][0]["node_id"] = "missing_node"
    dataset_dir = tmp_path / "dataset"
    _write_small_dataset(dataset_dir, invalid)
    output_dir = tmp_path / "report"

    with pytest.raises(ValueError, match="unbekannte KG-ID"):
        run_benchmark(ROOT, dataset_dir, output_dir)

    assert not output_dir.exists()


def test_cli_reports_missing_vector_index_without_writing(tmp_path: Path, capsys) -> None:
    project_root = tmp_path / "project"
    (project_root / "ontology").mkdir(parents=True)
    (project_root / "ontology" / "concepts.yaml").write_text("[]\n", encoding="utf-8")
    case = {
        "case_id": "expected-abstention",
        "category": "test",
        "surface": "unknown",
        "context": [],
        "expected_node_id": None,
        "expected_node_type": None,
        "source_refs": [
            {"qid": "Q1", "label": "item", "url": "https://www.wikidata.org/wiki/Q1"}
        ],
    }
    dataset_dir = tmp_path / "dataset"
    _write_small_dataset(dataset_dir, case)
    output_dir = tmp_path / "output"

    result = main([
        "--project-root", str(project_root),
        "--dataset", str(dataset_dir),
        "--output-dir", str(output_dir),
    ])

    assert result == 2
    assert "LanceDB-Vektorindex fehlt" in capsys.readouterr().err
    assert not output_dir.exists()


class _CorrectGrounder:
    def ground(self, surface, _config, context=None):
        return GroundedTerm(
            surface=surface,
            symbol_id="birds_fly",
            node_type="defeasible_rule",
            confidence=1.0,
        )

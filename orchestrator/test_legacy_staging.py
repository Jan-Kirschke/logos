"""Schreibspione für alle Legacy-Eingänge, ohne Netzwerk oder Projekt-KG."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import openai
import pytest
import requests
import yaml

from m1 import grounder as grounder_module
from m3 import tools
from m3.bootstrapper import OntologyBootstrapper
from m3.build_asp import materialize_asp
from m3.loader import load_kg
from orchestrator import pipeline
from orchestrator.agent import InvestigativeAgent
from orchestrator.crawler import ScholarCrawler


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    for name in ("OPENAI_API_KEY", "GEMINI_API_KEY", "SERPER_API_KEY"):
        monkeypatch.delenv(name, raising=False)

    def reject_network(*args, **kwargs):
        pytest.fail("Kein echter Netzwerkzugriff in Legacy-Tests erlaubt")

    monkeypatch.setattr(requests.sessions.Session, "request", reject_network)


@pytest.fixture
def research_responses(monkeypatch):
    monkeypatch.setenv("SERPER_API_KEY", "offline-test")
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test")
    response = Mock()
    response.json.return_value = {"organic": [{
        "title": "Synthetischer Kontrolltext, kein Publikationsnachweis",
        "link": "https://example.org/control",
        "snippet": "Rattlesnakes detect infrared radiation.",
    }]}
    search = Mock(return_value=response)
    monkeypatch.setattr(requests.Session, "post", search)
    proposals = {
        "concepts": [{"id": "reptile", "label": "Reptil"}],
        "entities": [{"id": "rattlesnake", "instanceOf": "reptile"}],
        "assertions": [{"entity_id": "rattlesnake", "property": "infrared_sensing", "value": True}],
    }
    completion = Mock(return_value=SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content=json.dumps(proposals))
    )]))
    monkeypatch.setattr(openai, "OpenAI", Mock(return_value=SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=completion))
    )))
    return search, completion


@pytest.fixture
def only_candidate_writes(tmp_path, monkeypatch):
    writes = []
    original_open = Path.open
    original_replace = Path.replace

    def check(path):
        relative = path.resolve().relative_to(tmp_path.resolve())
        assert relative.parts[0] == "candidates", f"Unzulässiger Schreibzugriff: {path}"
        writes.append(relative)

    def guarded_open(path, mode="r", *args, **kwargs):
        if any(flag in mode for flag in "wax+"):
            check(path)
        return original_open(path, mode, *args, **kwargs)

    def guarded_replace(path, target):
        check(Path(target))
        return original_replace(path, target)

    monkeypatch.setattr(Path, "open", guarded_open)
    monkeypatch.setattr(Path, "replace", guarded_replace)
    return writes


@pytest.mark.parametrize("entry", ["agent", "bootstrapper", "crawler"])
def test_legacy_entries_only_stage_unverified_proposals(
    entry, tmp_path, research_responses, only_candidate_writes
):
    if entry == "agent":
        result = InvestigativeAgent(project_root=tmp_path).investigate(
            "dracula", "flight_ability", "Kontrollfall"
        )
        assert result is False
    elif entry == "bootstrapper":
        result = OntologyBootstrapper(project_root=tmp_path).bootstrap_from_text(
            "Rattlesnakes detect infrared radiation."
        )
        assert result["entities"][0]["id"] == "rattlesnake"
    else:
        assert ScholarCrawler(project_root=tmp_path).crawl_and_bootstrap("rattlesnake") is False

    assert only_candidate_writes
    for path in (tmp_path / "candidates/unverified").glob("*.yaml"):
        record = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert record["status"] == "needs_review"
        assert "metrics" not in record
        assert "source_ref" not in record
    search, completion = research_responses
    assert search.called or completion.called, "Namen dürfen keine Mock-Inhalte auslösen"


@pytest.mark.parametrize("name", ["batman", "dracula", "rattlesnake", "viper"])
def test_names_never_generate_evidence_without_api_access(name, tmp_path, only_candidate_writes):
    assert InvestigativeAgent(project_root=tmp_path).investigate(name, "flight", "Test") is False
    assert ScholarCrawler(project_root=tmp_path).crawl_and_bootstrap(name) is False
    assert OntologyBootstrapper(project_root=tmp_path).bootstrap_from_text(name) == {}
    assert only_candidate_writes == []


def test_repeated_staging_is_idempotent(tmp_path, research_responses, only_candidate_writes):
    agent = InvestigativeAgent(project_root=tmp_path)
    for _ in range(2):
        assert agent.investigate("honeybee", "flight_ability", "Test") is False
    assert len(list((tmp_path / "candidates/unverified").glob("*.yaml"))) == 1


@pytest.mark.parametrize("bad_output", ["kein JSON", "[]"])
def test_invalid_extraction_never_falls_back_to_confirmation(
    bad_output, tmp_path, research_responses, only_candidate_writes
):
    _, completion = research_responses
    completion.return_value.choices[0].message.content = bad_output
    assert OntologyBootstrapper(project_root=tmp_path).bootstrap_from_text("viper") == {}
    assert only_candidate_writes == []


@pytest.fixture
def question_root(tmp_path, monkeypatch):
    ontology = tmp_path / "ontology"
    ontology.mkdir()
    (ontology / "concepts.yaml").write_text("- id: insect\n  label: Insekt\n", encoding="utf-8")
    (ontology / "properties.yaml").write_text(
        "- id: flight_ability\n  label: flight ability\n", encoding="utf-8"
    )
    facts = tmp_path / "facts"
    facts.mkdir()
    (facts / "animals.yaml").write_text(
        "- id: honeybee\n  instanceOf: insect\n", encoding="utf-8"
    )
    build = tmp_path / "build"
    build.mkdir()
    (build / "program.lp").write_text(materialize_asp(load_kg(tmp_path)), encoding="utf-8")
    from lnn.lir import LIRNode

    monkeypatch.setattr(
        pipeline, "parse_to_lir",
        lambda _: LIRNode.atom("flight_ability", ["honeybee"]),
    )
    monkeypatch.setattr(pipeline, "_project_root", lambda: tmp_path)
    monkeypatch.setattr(tools, "_project_root", lambda: tmp_path)
    monkeypatch.setattr(grounder_module, "open_table", Mock())
    tools._kg.cache_clear()
    pipeline._default_orchestrator.cache_clear()
    yield tmp_path
    tools._kg.cache_clear()
    pipeline._default_orchestrator.cache_clear()


@pytest.mark.parametrize("convenience", [False, True])
def test_questions_research_only_on_explicit_request(
    question_root, monkeypatch, research_responses, only_candidate_writes, convenience
):
    monkeypatch.delenv("OPENAI_API_KEY")
    grounder = grounder_module.Grounder(question_root)
    monkeypatch.setattr(pipeline, "default_grounder", lambda: grounder)
    ask = pipeline.ask if convenience else pipeline.Orchestrator(grounder=grounder).ask
    search, _ = research_responses

    answer = ask("Does honeybee have flight_ability?", run_lnn=False)

    assert answer.parsed_entity == "honeybee"
    search.assert_not_called()
    assert only_candidate_writes == []

    researched = ask("Does honeybee have flight_ability?", run_lnn=False, investigate=True)

    assert search.call_count == 1
    assert only_candidate_writes
    assert researched.verdict == answer.verdict
    assert researched.trace.events[-1].step == "investigate"

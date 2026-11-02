"""Offline-Reproduktionen der drei Fehler vor dem kontrollierten Wachstumspfad."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
import requests
import yaml

from m3 import tools
from m3.build_asp import materialize_asp
from m3.loader import load_kg
from orchestrator.agent import InvestigativeAgent
from orchestrator.knowledge_growth import (
    CandidateRepository,
    Evidence,
    GrowthConfig,
    GrowthService,
    GrowthTopic,
    KnowledgeCandidate,
    KnowledgeClaim,
    PromotionPolicy,
    VerifiedPublicationMetadata,
    YamlFactPromoter,
)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("SERPER_API_KEY", raising=False)

    def reject_network(*args, **kwargs):
        pytest.fail("Regressionstests dürfen keine Netzwerkaufrufe ausführen")

    monkeypatch.setattr(requests.sessions.Session, "request", reject_network)


@pytest.fixture
def biology_root(tmp_path):
    domain = tmp_path / "datasets" / "biology"
    domain.mkdir(parents=True)
    for name, records in {
        "concepts": [{"id": "insect", "label": "Insekt"}],
        "properties": [{"id": "flight_ability", "label": "Flugfähigkeit"}],
        "entities": [{
            "id": "honeybee",
            "instanceOf": "insect",
            "lacksProperty": [{"property": "flight_ability", "confidence": 0.9}],
        }],
    }.items():
        (domain / f"{name}.yaml").write_text(yaml.safe_dump(records), encoding="utf-8")
    return tmp_path


def test_legacy_agent_does_not_confirm_a_contradicting_snippet(monkeypatch, tmp_path):
    monkeypatch.setenv("SERPER_API_KEY", "offline-test")
    response = Mock(status_code=200)
    response.json.return_value = {"organic": [{
        "title": "Negativer Kontrollbeleg",
        "link": "https://example.org/negative-control",
        "snippet": "The tested honeybee cannot fly; the flight claim is contradicted.",
        "year": "2026",
        "citations": 500,
        "impact_factor": 20.0,
        "peer_reviewed": True,
    }]}
    monkeypatch.setattr(requests.Session, "post", Mock(return_value=response))

    resolved = InvestigativeAgent(project_root=tmp_path).investigate(
        "honeybee", "flight_ability", "Kontrollfall"
    )

    assert resolved is False, "Ein widersprechender Treffer ist keine Bestätigung"
    assert not (tmp_path / "facts").exists()
    assert not (tmp_path / "ontology").exists()
    assert len(list((tmp_path / "candidates/unverified").glob("*.yaml"))) == 1


def test_growth_does_not_promote_against_active_negative_knowledge(biology_root):
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="honeybee", predicate="flight_ability", value=True, domain="biology"
        ),
        evidence=[
            Evidence(
                work_id=f"control:{index}",
                title=f"Synthetischer Testbeleg {index}",
                url=f"https://example.org/control/{index}",
                authors=[f"Kontrollautor {index}"],
                published_date="2024-01-01",
                excerpt="Honeybees fly.",
                peer_reviewed=True,
                sts=0.82,
                verified_metadata=VerifiedPublicationMetadata(
                    canonical_work_id=f"control:{index}",
                    version_id="publisher-v1",
                    verification_ref=f"fixture://control/{index}",
                    verified_by="manual-regression",
                    verified_at=datetime(2024, 1, 2, tzinfo=UTC),
                    title=f"Verified control {index}",
                    url=f"https://example.org/control/{index}",
                    authors=[f"Control author {index}"],
                    venue="Control journal",
                    published_date="2024-01-01",
                    citations=500,
                    impact_factor=20.0,
                    peer_reviewed=True,
                    origin_ids=[],
                ),
            )
            for index in (1, 2)
        ],
    )
    before = (biology_root / "datasets/biology/entities.yaml").read_bytes()
    repository = CandidateRepository(biology_root / "candidates")
    service = GrowthService(
        search=Mock(search=Mock(return_value=[])),
        extractor=Mock(extract=Mock(return_value=[candidate])),
        repository=repository,
        promoter=YamlFactPromoter(biology_root),
        policy=PromotionPolicy(),
        active_knowledge=lambda: load_kg(biology_root),
    )

    report = service.run(
        [GrowthTopic(query="bee flight", domain="biology")],
        GrowthConfig(allowed_domains={"biology"}),
    )

    assert report.promotions == 0, "Bestandskonflikte dürfen nicht automatisch ersetzt werden"
    assert repository.get(candidate.id).status == "conflict"
    assert (biology_root / "datasets/biology/entities.yaml").read_bytes() == before


def test_missing_derivation_is_unknown_not_false(biology_root, monkeypatch):
    entities = biology_root / "datasets/biology/entities.yaml"
    entities.write_text(
        yaml.safe_dump([{"id": "honeybee", "instanceOf": "insect"}]), encoding="utf-8"
    )
    kg = load_kg(biology_root)
    build = biology_root / "build"
    build.mkdir()
    (build / "program.lp").write_text(materialize_asp(kg), encoding="utf-8")
    monkeypatch.setattr(tools, "_project_root", lambda: biology_root)
    tools._kg.cache_clear()
    try:
        result = tools.query("has_flight_ability", "honeybee")
    finally:
        tools._kg.cache_clear()

    assert result["holds"] is None, "Fehlende Ableitung ist kein negatives Weltwissen"
    assert result["truth_status"] == "unknown"

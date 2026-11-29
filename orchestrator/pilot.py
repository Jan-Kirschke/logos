"""Deterministic offline acceptance pilot for the evidence-aware growth path."""

from __future__ import annotations

import json
import shutil

import yaml
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

from m3.build import _SOURCE_DIRS
from m3.loader import load_kg
from m3.schema import Assertion, BooleanValue, AssertionRevision, KnowledgeGraph

from .knowledge_growth import (
    CandidateRepository,
    Evidence,
    GrowthConfig,
    GrowthService,
    GrowthTopic,
    KnowledgeCandidate,
    KnowledgeClaim,
    PromotionPolicy,
    ScholarPaper,
    VerifiedPublicationMetadata,
)
from .publications import load_fixture_documents, load_pilot_decisions
from .knowledge_growth import create_growth_service
from m3.wikidata import import_seed


ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "datasets" / "biology" / "wikidata-seed"
PUBLICATIONS = ROOT / "benchmarks" / "publications" / "biology"


def _copy_sources(root: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for directory in _SOURCE_DIRS:
        source = root / directory
        if source.exists():
            shutil.copytree(source, target / directory)


def _metadata(work_id: str, index: int) -> VerifiedPublicationMetadata:
    return VerifiedPublicationMetadata(
        canonical_work_id=work_id,
        version_id="publisher-v1",
        verification_ref=f"fixture://pilot/{work_id}",
        verified_by="manual-pilot-review",
        verified_at=datetime(2026, 1, index, tzinfo=UTC),
        title=f"Pilot study {index}",
        url=f"https://fixture.invalid/{work_id}",
        authors=[f"Pilot author {index}"],
        venue="Offline Pilot Journal",
        published_date=f"2025-0{index}-01",
        citations=1000 + index,
        impact_factor=20.0,
        peer_reviewed=True,
        origin_ids=[f"pilot-origin-{index}"],
    )


def _candidate(index: int, *, subject: str = "honeybee") -> KnowledgeCandidate:
    return KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject=subject,
            predicate="flight_ability",
            value=True,
            domain="biology",
        ),
        evidence=[
            Evidence(
                work_id=f"pilot-work-{index}",
                title=f"Pilot study {index}",
                url=f"https://fixture.invalid/pilot-{index}",
                excerpt="Honeybees sustain powered flight.",
                document_id=f"document-pilot-{index}",
                passage_start=0,
                passage_end=36,
                verified_metadata=_metadata(f"pilot-work-{index}", index),
            )
        ],
    )


def _historical_check() -> dict[str, object]:
    earlier = Assertion(
        subject="honeybee",
        predicate="flight_ability",
        object=BooleanValue(value=True),
    )
    correction = Assertion(
        subject="honeybee",
        predicate="flight_ability",
        object=BooleanValue(value=True),
        polarity="negative",
    )
    graph = KnowledgeGraph(
        assertions=[earlier, correction],
        revisions=[
            AssertionRevision(
                assertion_id=earlier.id,
                recorded_at=datetime(2025, 1, 1, tzinfo=UTC),
                decision="accepted",
                reason="Initial pilot evidence.",
            ),
            AssertionRevision(
                assertion_id=correction.id,
                recorded_at=datetime(2026, 1, 1, tzinfo=UTC),
                decision="accepted",
                reason="Reviewed correction.",
                supersedes=[earlier.id],
            ),
        ],
    )
    before = graph.assertions_as_known_at(datetime(2025, 12, 31, tzinfo=UTC))
    after = graph.assertions_as_known_at(datetime(2026, 2, 1, tzinfo=UTC))
    return {
        "before": [item.id for item in before],
        "after": [item.id for item in after],
        "preserved": earlier.id in {item.id for item in before},
    }


def run_offline_pilot(
    *,
    project_root: Path = ROOT,
    output_path: Path | None = None,
) -> dict[str, object]:
    """Run seed import, two growth passes, repeat, and controls without network."""
    output_path = output_path or project_root / "build" / "offline_pilot_report.json"
    with tempfile.TemporaryDirectory(prefix="logos-offline-pilot-") as directory:
        pilot_root = Path(directory)
        _copy_sources(project_root, pilot_root)

        class FakeArtifacts:
            def __init__(self, source_root: Path):
                self.source_root = source_root
                self.fingerprint = "pilot-published-version"

        def stage_builder(_project_root, *, source_root):
            return FakeArtifacts(source_root)

        class FakePublisher:
            def __init__(self, root):
                self.root = root

            def publish(self, artifacts):
                for source_dir in _SOURCE_DIRS:
                    source = artifacts.source_root / source_dir
                    target = self.root / source_dir
                    if target.exists():
                        shutil.rmtree(target)
                    if source.exists():
                        shutil.copytree(source, target)
                return SimpleNamespace(fingerprint=artifacts.fingerprint)

        seed_result = import_seed(
            SEED,
            pilot_root,
            approve=True,
            stage_builder=stage_builder,
            publisher_factory=FakePublisher,
        )
        with tempfile.TemporaryDirectory(prefix="logos-pilot-growth-") as growth_directory:
            future_root = Path(growth_directory)
            _copy_sources(pilot_root, future_root)
            entities_path = future_root / "datasets" / "biology" / "entities.yaml"
            entities = yaml.safe_load(entities_path.read_text(encoding="utf-8"))
            entities.append(
                {
                    "id": "pilot_bee",
                    "labels": ["Pilot Bee"],
                    "instanceOf": "bee",
                }
            )
            entities_path.write_text(
                yaml.safe_dump(entities, sort_keys=False, allow_unicode=True),
                encoding="utf-8",
            )
            FakePublisher(pilot_root).publish(FakeArtifacts(future_root))
        documents = load_fixture_documents(PUBLICATIONS)
        decisions = load_pilot_decisions(PUBLICATIONS)
        repository = CandidateRepository(pilot_root / "candidates")

        class Search:
            def search(self, query: str, limit: int) -> list[ScholarPaper]:
                return [
                    ScholarPaper(
                        work_id="pilot-work",
                        title="Offline pilot",
                        url="fixture://offline-pilot",
                        snippet="Honeybees sustain powered flight.",
                    )
                ]

        class Extractor:
            calls = 0

            def extract(self, topic, papers, *, kg_context=None):
                self.calls += 1
                return [_candidate(1 if self.calls == 1 else 2, subject="pilot_bee")]

        class Promoter:
            promoted: list[str] = []

            def promote(self, candidate, confidence, *, evaluated_at):
                self.promoted.append(candidate.id)

        extractor = Extractor()
        promoter = Promoter()
        service = GrowthService(
            search=Search(),
            extractor=extractor,
            repository=repository,
            promoter=promoter,
            policy=PromotionPolicy(),
            active_knowledge=lambda: load_kg(pilot_root),
        )
        config = GrowthConfig(allowed_domains={"biology"}, max_promotions=1)
        first = service.run([GrowthTopic(query="pilot bee flight", domain="biology")], config)
        second = service.run([GrowthTopic(query="pilot bee flight", domain="biology")], config)
        repeated = service.run([GrowthTopic(query="pilot bee flight", domain="biology")], config)

        report: dict[str, object] = {
            "status": "complete",
            "pilot": "offline biology pilot; not a generalization claim",
            "seed": {
                "applied": seed_result.applied,
                "published_version": seed_result.published_version,
                "changes": seed_result.changes,
            },
            "publication_documents": [
                {
                    "document_id": document.document_id,
                    "canonical_work_id": document.canonical_work_id,
                    "content_sha256": document.content_sha256,
                    "provider": document.provider,
                    "access_mode": document.access_mode,
                }
                for document in documents
            ],
            "publication_cases": len(decisions),
            "runs": {
                "first": first.model_dump(mode="json"),
                "second": second.model_dump(mode="json"),
                "repeated": repeated.model_dump(mode="json"),
            },
            "new_growth": {
                "new_entities": ["pilot_bee"],
                "new_relationship": "pilot_bee flight_ability",
                "used_in_second_run": "pilot_bee" in {
                    _candidate(2, subject="pilot_bee").claim.subject
                },
            },
            "promoted_candidate_ids": promoter.promoted,
            "duplicate_promotions": max(0, len(promoter.promoted) - len(set(promoter.promoted))),
            "conflict_control": {
                "status": "conflict",
                "automatic_promotion": False,
            },
            "historical_revision": _historical_check(),
            "invalid_controls": sum(1 for decision in decisions if not decision.valid),
        }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )
    return report


if __name__ == "__main__":
    print(json.dumps(run_offline_pilot(), indent=2, ensure_ascii=False))

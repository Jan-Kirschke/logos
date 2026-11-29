from __future__ import annotations

from datetime import UTC, datetime

import pytest

from m3.schema import KnowledgeGraph
from orchestrator.context_workspace import ContextGap, ContextWorkspace
from orchestrator.incentive_pilot import run_incentive_pilot
from orchestrator.incentives import ContributionEvent, RewardLedger, RewardPolicy
from orchestrator.knowledge_growth import (
    CandidateRepository,
    Evidence,
    GrowthConfig,
    GrowthService,
    GrowthTopic,
    KnowledgeCandidate,
    KnowledgeClaim,
    PromotionDecision,
    PromotionPolicy,
)


def event(**overrides) -> ContributionEvent:
    values = {
        "contributor_id": "contributor-a",
        "candidate_id": "candidate-1",
        "evidence_ids": ["evidence-1"],
        "independence_keys": ["work-1"],
        "source_version": "kg-before",
        "result_version": "kg-after",
        "created_at": datetime(2026, 1, 1, tzinfo=UTC),
    }
    values.update(overrides)
    return ContributionEvent(**values)


def test_incentive_pilot_keeps_truth_and_money_separate(tmp_path):
    report = run_incentive_pilot(tmp_path / "incentive-report.json")

    assert report["status"] == "complete"
    assert report["settled_rewards"] == 1
    assert report["held_controls"] == 1
    assert report["truth_status_changed"] is False
    assert report["external_payment"] is False


def test_reward_ledger_links_workspace_gaps_without_changing_reward_score(tmp_path):
    ledger = RewardLedger(tmp_path / "contexts")
    workspace = ContextWorkspace(
        id="context_id",
        question="Why does the bee fly?",
        kg_version="kg_v1",
        gaps=[ContextGap(id="gap_1", description="Missing premise", reason="unknown")],
    )
    contribution = event()
    linked = ledger.submit(contribution, context_workspace=workspace)

    assert linked.context_id == workspace.id
    assert linked.context_gap_ids == ["gap_1"]
    assert linked.id == contribution.id
    assert ledger.events()[0].context_id == workspace.id
    plain_reward = RewardPolicy().evaluate(
        contribution, promoted=False, novel=False, source_quality=0.5, independent=False
    )
    linked_reward = RewardPolicy().evaluate(
        linked, promoted=False, novel=False, source_quality=0.5, independent=False
    )
    assert linked_reward.score == plain_reward.score
    assert linked_reward.status == plain_reward.status


def test_idempotent_event_replay_can_attach_context_reference(tmp_path):
    ledger = RewardLedger(tmp_path / "context-replay")
    contribution = event()
    ledger.submit(contribution)
    workspace = ContextWorkspace(
        id="context_replay",
        question="Question",
        kg_version="kg_v1",
        gaps=[ContextGap(id="gap_1", description="Missing", reason="unknown")],
    )

    linked = ledger.submit(contribution, context_workspace=workspace)
    replayed = ledger.submit(contribution, context_workspace=workspace)

    assert linked.id == contribution.id
    assert replayed.context_id == workspace.id
    assert replayed.context_gap_ids == ["gap_1"]
    assert len(ledger.events()) == 1
    with pytest.raises(ValueError, match="another context"):
        ledger.submit(contribution, context_workspace=workspace.model_copy(update={"id": "other"}))


def test_contribution_and_settlement_ids_are_stable_and_auditable():
    first = event()
    second = event()

    assert first.id == second.id
    settlement = RewardPolicy().evaluate(
        first,
        promoted=True,
        novel=True,
        source_quality=1.0,
        independent=True,
        stable=True,
    )
    assert settlement.status == "settled"
    assert settlement.score > 0
    assert {factor.name for factor in settlement.factors} == {
        "novelty",
        "source_quality",
        "independence",
        "conflict_resolution",
        "reuse",
        "stability",
    }


def test_ledger_is_idempotent_and_rejects_unknown_references(tmp_path):
    ledger = RewardLedger(tmp_path / "ledger")
    contribution = event()

    assert ledger.submit(contribution) == contribution
    assert ledger.submit(contribution) == contribution
    assert len(ledger.events()) == 1

    with pytest.raises(ValueError, match="duplicate contribution"):
        ledger.submit(event(contributor_id="other"))

    with pytest.raises(ValueError, match="unknown candidate"):
        ledger.validate_references(
            contribution,
            candidate_ids=set(),
            evidence_ids={"evidence-1"},
        )


def test_growth_passes_one_workspace_to_extractor_policy_and_reward_ledger(tmp_path):
    workspace = ContextWorkspace(
        id="shared_context",
        question="Why can a bee fly?",
        kg_version="kg_v1",
        gaps=[ContextGap(id="gap_1", description="Missing mechanism", reason="unknown")],
    )
    claim = KnowledgeClaim(subject="bee", predicate="flies", value=True, domain="biology")

    class Search:
        def search(self, query, limit):
            return []

    class Extractor:
        def extract(self, topic, papers, *, kg_context=None, context_workspace=None):
            assert context_workspace is workspace
            return [KnowledgeCandidate(
                claim=claim,
                evidence=[Evidence(
                    work_id="work-1", title="Study", url="https://example.org/study",
                    excerpt="Bees fly.", context_id=context_workspace.id,
                )],
            )]

    class Policy:
        def evaluate(self, candidate, **kwargs):
            assert kwargs["context_workspace"] is workspace
            return PromotionDecision(action="keep", confidence=0.5, reason="no promotion")

    class Promoter:
        def promote(self, candidate, confidence, *, evaluated_at):
            raise AssertionError("keep decisions must not promote")

    ledger = RewardLedger(tmp_path / "context-ledger")
    service = GrowthService(
        search=Search(),
        extractor=Extractor(),
        repository=CandidateRepository(tmp_path / "context-candidates"),
        promoter=Promoter(),
        policy=Policy(),
        active_knowledge=lambda: KnowledgeGraph(),
        reward_ledger=ledger,
    )
    report = service.run(
        [GrowthTopic(query="bee flight", domain="biology")],
        GrowthConfig(mode="bounded", allowed_domains={"biology"}),
        context_workspace=workspace,
    )

    assert report.promotions == 0
    assert len(ledger.events()) == 1
    assert ledger.events()[0].context_id == workspace.id
    assert ledger.events()[0].context_gap_ids == ["gap_1"]


def test_offline_growth_two_runs_settle_once_and_keep_conflict_out(tmp_path):
    claim = KnowledgeClaim(subject="bee", predicate="flies", value=True, domain="biology")

    class Search:
        def search(self, query, limit):
            return []

    class Extractor:
        calls = 0

        def extract(self, topic, papers, *, kg_context=None):
            self.calls += 1
            if self.calls < 3:
                return [KnowledgeCandidate(
                    claim=claim,
                    evidence=[Evidence(
                        work_id=f"work-{self.calls}",
                        title="Study",
                        url="https://example.org/study",
                        excerpt="Bees fly.",
                    )],
                )]
            return [KnowledgeCandidate(
                claim=KnowledgeClaim(subject="bee", predicate="flies", value=False, domain="biology"),
                evidence=[Evidence(
                    work_id="conflict-work",
                    title="Conflict study",
                    url="https://example.org/conflict",
                    excerpt="The claim is contradicted.",
                )],
            )]

    class Policy:
        def evaluate(self, candidate, **kwargs):
            return PromotionDecision(
                action="promote" if candidate.claim.value else "conflict",
                confidence=0.9,
                reason="pilot policy",
            )

    class Promoter:
        calls = 0

        def promote(self, candidate, confidence, *, evaluated_at):
            self.calls += 1

    repository = CandidateRepository(tmp_path / "candidates")
    ledger = RewardLedger(tmp_path / "incentives")
    service = GrowthService(
        search=Search(),
        extractor=Extractor(),
        repository=repository,
        promoter=Promoter(),
        policy=Policy(),
        active_knowledge=lambda: KnowledgeGraph(),
        reward_ledger=ledger,
    )
    config = GrowthConfig(mode="bounded", allowed_domains={"biology"})
    first = service.run([GrowthTopic(query="bee", domain="biology")], config)
    second = service.run([GrowthTopic(query="bee", domain="biology")], config)
    third = service.run([GrowthTopic(query="bee", domain="biology")], config)

    assert first.promotions == 1
    assert second.promotions == 0
    assert third.promotions == 0
    assert len(ledger.events()) == 2
    assert len(ledger.settlements()) == 2
    assert repository.get(KnowledgeCandidate(claim=claim).id).status == "promoted"


def test_growth_dry_run_previews_reward_without_persisting_or_changing_truth(tmp_path):
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="bee",
            predicate="flies",
            value=True,
            domain="biology",
        ),
        evidence=[
            Evidence(
                work_id="work-1",
                title="Unverified work",
                url="https://example.org/work-1",
                excerpt="Bees fly.",
            )
        ],
    )

    class Search:
        def search(self, query, limit):
            return []

    class Extractor:
        model = "test-model"

        def extract(self, topic, papers, *, kg_context=None):
            return [candidate]

    class Repository:
        def merge(self, item):
            return item

        def related_candidates(self, item):
            return []

        def save(self, item):
            raise AssertionError("dry-run must not persist candidates")

    ledger = RewardLedger(tmp_path / "ledger")
    report = GrowthService(
        search=Search(),
        extractor=Extractor(),
        repository=Repository(),
        promoter=object(),
        policy=PromotionPolicy(),
        active_knowledge=lambda: KnowledgeGraph(),
        reward_ledger=ledger,
        contributor_id="research-agent",
    ).run(
        [GrowthTopic(query="bee flight", domain="biology")],
        GrowthConfig(mode="bounded", allowed_domains={"biology"}, dry_run=True),
    )

    assert len(report.reward_previews) == 1
    assert report.reward_previews[0]["status"] == "held"
    assert ledger.events() == []
    assert ledger.settlements() == []


def test_synthetic_contribution_is_held_and_settlement_can_reverse(tmp_path):
    ledger = RewardLedger(tmp_path / "ledger")
    synthetic = event(synthetic=True)
    ledger.submit(synthetic)
    held = RewardPolicy().evaluate(
        synthetic,
        promoted=True,
        novel=True,
        source_quality=1.0,
        independent=True,
        stable=True,
    )
    ledger.settle(held)

    assert held.status == "held"
    reversed_settlement = ledger.reverse(synthetic.id, reason="synthetic source detected")

    assert reversed_settlement.status == "reversed"
    assert ledger.settlements()[0].status == "reversed"


def test_held_reward_cannot_become_settled_without_stability(tmp_path):
    ledger = RewardLedger(tmp_path / "ledger")
    contribution = event()
    ledger.submit(contribution)
    settlement = RewardPolicy().evaluate(
        contribution,
        promoted=False,
        novel=True,
        source_quality=1.0,
        independent=True,
    )

    stored = ledger.settle(settlement)

    assert stored.status == "held"
    assert ledger.settlements()[0].status == "held"

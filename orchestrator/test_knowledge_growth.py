from __future__ import annotations

from datetime import UTC, datetime

import pytest
import yaml

from m3.loader import load_kg
from m3.schema import (
    Assertion,
    AssertionCondition,
    BooleanValue,
    Concept,
    DateBoundary,
    DatePoint,
    Entity,
    EntityValue,
    IntervalValidity,
    KnowledgeGraph,
    Property,
    PropertyAssertion,
)
from orchestrator.context_workspace import ContextWorkspace
from orchestrator.knowledge_growth import (
    CandidateRepository,
    DecisionBatch,
    DecisionBatchService,
    EntityProposal,
    Evidence,
    GrowthConfig,
    GrowthService,
    GrowthTopic,
    KnowledgeCandidate,
    KnowledgeClaim,
    OntologyProposal,
    OpenAIClaimExtractor,
    PromotionPolicy,
    ReviewDecision,
    ScholarPaper,
    SerperScholarSearch,
    VerifiedPublicationMetadata,
    YamlFactPromoter,
    _compare_assertions,
    main,
)


def verified_metadata(
    work_id: str,
    *,
    canonical_work_id: str | None = None,
    version_id: str = "publisher-v1",
    authors: list[str] | None = None,
    origin_ids: list[str] | None = None,
    peer_reviewed: bool = True,
) -> VerifiedPublicationMetadata:
    return VerifiedPublicationMetadata(
        canonical_work_id=canonical_work_id or work_id,
        version_id=version_id,
        verification_ref=f"fixture://metadata/{work_id}/{version_id}",
        verified_by="manual-review",
        verified_at=datetime(2024, 1, 2, tzinfo=UTC),
        title=f"Verified {work_id}",
        url=f"https://example.org/publication/{work_id}",
        authors=authors if authors is not None else [f"Author {work_id}"],
        venue="Journal of Bees",
        published_date="2024-01-01",
        citations=500,
        impact_factor=20.0 if peer_reviewed else None,
        peer_reviewed=peer_reviewed,
        origin_ids=origin_ids if origin_ids is not None else [],
    )


def interval(start: str, end: str) -> IntervalValidity:
    return IntervalValidity(
        valid_from=DateBoundary(
            state="date", value=DatePoint(value=start, precision="day")
        ),
        valid_to=DateBoundary(
            state="date", value=DatePoint(value=end, precision="day")
        ),
    )


def active_knowledge(
    subjects: tuple[str, ...] = ("honeybee",),
    *,
    assertions: tuple[Assertion, ...] = (),
    cardinality: str = "one",
    legacy_negative: tuple[str, ...] = (),
) -> KnowledgeGraph:
    return KnowledgeGraph(
        concepts={"animal": Concept(id="animal", label="Animal")},
        properties={
            "flight_ability": Property(
                id="flight_ability", label="Flight ability", cardinality=cardinality
            ),
            "environment": Property(id="environment", label="Environment"),
        },
        entities={
            subject: Entity(
                id=subject,
                labels=[subject],
                instanceOf="animal",
                lacksProperty=(
                    [PropertyAssertion(property="flight_ability")]
                    if subject in legacy_negative
                    else []
                ),
            )
            for subject in subjects
        },
        assertions=list(assertions),
    )


def boolean_candidate(
    *,
    polarity: str = "positive",
    validity: IntervalValidity | None = None,
    conditions: tuple[AssertionCondition, ...] = (),
    evidence_prefix: str = "candidate",
) -> KnowledgeCandidate:
    assertion_args = {
        "subject": "honeybee",
        "predicate": "flight_ability",
        "object": BooleanValue(value=True),
        "polarity": polarity,
        "conditions": list(conditions),
    }
    if validity is not None:
        assertion_args["validity"] = validity
    return KnowledgeCandidate(
        claim=KnowledgeClaim(
            assertion=Assertion(**assertion_args), domain="biology"
        ),
        evidence=[
            Evidence(
                work_id=f"{evidence_prefix}-{index}",
                title=f"Study {index}",
                url=f"https://example.org/{evidence_prefix}/{index}",
                excerpt="Honeybees fly.",
                verified_metadata=verified_metadata(f"{evidence_prefix}-{index}"),
            )
            for index in (1, 2)
        ],
    )


def test_candidate_repository_round_trips_auditable_yaml(tmp_path):
    repository = CandidateRepository(tmp_path / "candidates")
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="honeybee",
            predicate="flight_ability",
            value=True,
            domain="biology",
        ),
        evidence=[
            Evidence(
                work_id="doi:10.1000/example",
                title="Honeybee flight",
                url="https://doi.org/10.1000/example",
                authors=["Ada Example"],
                venue="Journal of Insect Flight",
                published_date="2024-01-01",
                excerpt="Honeybees sustain powered flight.",
                peer_reviewed=True,
                sts=0.82,
                verified_metadata=verified_metadata("doi:10.1000/example"),
            )
        ],
    )

    repository.save(candidate)

    restored = repository.get(candidate.id)
    stored_yaml = yaml.safe_load(
        (tmp_path / "candidates" / f"{candidate.id}.yaml").read_text(encoding="utf-8")
    )
    assert restored == candidate
    assert "assertion" in stored_yaml["claim"]
    assert stored_yaml["claim"]["assertion"]["polarity"] == "positive"
    assert (
        stored_yaml["evidence"][0]["verified_metadata"]["verification_ref"]
        == "fixture://metadata/doi:10.1000/example/publisher-v1"
    )
    assert (tmp_path / "candidates" / f"{candidate.id}.yaml").is_file()


def test_candidate_repository_merges_evidence_without_a_legacy_score(tmp_path):
    repository = CandidateRepository(tmp_path / "candidates")
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="honeybee", predicate="flight_ability", value=True, domain="biology"
        ),
        evidence=[
            Evidence(
                work_id="unknown-score-work",
                title="Unverified source",
                url="https://example.org/unknown-score",
                excerpt="Honeybees fly.",
            )
        ],
    )

    repository.save(candidate)

    assert repository.merge(candidate) == candidate


def test_candidate_repository_reads_legacy_boolean_claim_yaml(tmp_path):
    repository = CandidateRepository(tmp_path / "candidates")
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="honeybee", predicate="flight_ability", value=False, domain="biology"
        )
    )
    legacy = {
        "id": candidate.id,
        "claim": {
            "subject": "honeybee",
            "predicate": "flight_ability",
            "value": False,
            "domain": "biology",
        },
        "evidence": [],
        "status": "pending",
    }
    repository.root.mkdir()
    (repository.root / f"{candidate.id}.yaml").write_text(
        yaml.safe_dump(legacy), encoding="utf-8"
    )

    restored = repository.get(candidate.id)

    assert restored.claim.assertion.polarity == "negative"
    assert restored.claim.value is False


def test_policy_promotes_fact_backed_by_two_independent_peer_reviewed_sources():
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="honeybee",
            predicate="flight_ability",
            value=True,
            domain="biology",
        ),
        evidence=[
            Evidence(
                work_id="doi:10.1000/first",
                title="First flight study",
                url="https://doi.org/10.1000/first",
                authors=["Ada Example"],
                venue="Journal A",
                published_date="2024-01-01",
                excerpt="Honeybees sustain powered flight.",
                peer_reviewed=True,
                sts=0.80,
                verified_metadata=verified_metadata("doi:10.1000/first"),
            ),
            Evidence(
                work_id="doi:10.1000/second",
                title="Independent flight study",
                url="https://doi.org/10.1000/second",
                authors=["Grace Example"],
                venue="Journal B",
                published_date="2023-01-01",
                excerpt="Honeybee workers fly between flowers.",
                peer_reviewed=True,
                sts=0.82,
                verified_metadata=verified_metadata("doi:10.1000/second"),
            ),
        ],
    )

    decision = PromotionPolicy().evaluate(
        candidate, active_knowledge=active_knowledge()
    )

    assert decision.action == "promote"
    assert decision.confidence > 0.85


def test_active_negative_knowledge_blocks_higher_scoring_replacement():
    candidate = boolean_candidate()
    kg = active_knowledge(legacy_negative=("honeybee",))

    decision = PromotionPolicy().evaluate(
        candidate,
        active_knowledge=kg,
        evaluated_at=datetime(2025, 1, 1, tzinfo=UTC),
    )

    assert decision.action == "conflict"
    assert decision.confidence > 0.85
    assert "active assertion" in decision.reason


def test_matching_active_assertion_is_not_promoted_a_second_time():
    candidate = boolean_candidate()
    kg = active_knowledge(assertions=(candidate.claim.assertion,))

    decision = PromotionPolicy().evaluate(
        candidate,
        active_knowledge=kg,
        evaluated_at=datetime(2025, 1, 1, tzinfo=UTC),
    )

    assert decision.action == "keep"
    assert "already active" in decision.reason


def test_non_overlapping_active_validity_periods_do_not_conflict():
    candidate = boolean_candidate(validity=interval("2020-01-01", "2021-01-01"))
    active = Assertion(
        subject="honeybee",
        predicate="flight_ability",
        object=BooleanValue(value=True),
        polarity="negative",
        validity=interval("2021-01-01", "2022-01-01"),
    )

    decision = PromotionPolicy().evaluate(
        candidate,
        active_knowledge=active_knowledge(assertions=(active,)),
        evaluated_at=datetime(2025, 1, 1, tzinfo=UTC),
    )

    assert decision.action == "promote"


def test_unspecified_active_validity_is_not_assumed_timeless_or_disjoint():
    candidate = boolean_candidate(validity=interval("2020-01-01", "2021-01-01"))
    active = Assertion(
        subject="honeybee",
        predicate="flight_ability",
        object=BooleanValue(value=True),
        polarity="negative",
    )

    decision = PromotionPolicy().evaluate(
        candidate,
        active_knowledge=active_knowledge(assertions=(active,)),
        evaluated_at=datetime(2025, 1, 1, tzinfo=UTC),
    )

    assert decision.action == "needs_review"
    assert "time comparability" in decision.reason


def test_unclear_active_context_requires_review_but_disjoint_conditions_do_not():
    condition = AssertionCondition(key="environment", value=BooleanValue(value=True))
    candidate = boolean_candidate(conditions=(condition,))
    active = Assertion(
        subject="honeybee",
        predicate="flight_ability",
        object=BooleanValue(value=True),
        polarity="negative",
    )
    uncertain = PromotionPolicy().evaluate(
        candidate,
        active_knowledge=active_knowledge(assertions=(active,)),
        evaluated_at=datetime(2025, 1, 1, tzinfo=UTC),
    )
    disjoint = Assertion(
        subject="honeybee",
        predicate="flight_ability",
        object=BooleanValue(value=True),
        polarity="negative",
        conditions=[
            AssertionCondition(key="environment", value=BooleanValue(value=False))
        ],
    )
    separate = PromotionPolicy().evaluate(
        candidate,
        active_knowledge=active_knowledge(assertions=(disjoint,)),
        evaluated_at=datetime(2025, 1, 1, tzinfo=UTC),
    )

    assert uncertain.action == "needs_review"
    assert "unclear" in uncertain.reason
    assert separate.action == "promote"


def test_open_counter_candidate_with_unclear_conditions_requires_review(tmp_path):
    condition = AssertionCondition(key="environment", value=BooleanValue(value=True))
    candidate = boolean_candidate(conditions=(condition,))
    counter = boolean_candidate(polarity="negative", evidence_prefix="counter")
    repository = CandidateRepository(tmp_path / "candidates")
    repository.save(counter)

    decision = PromotionPolicy().evaluate(
        candidate,
        related_candidates=repository.related_candidates(candidate),
        active_knowledge=active_knowledge(),
        evaluated_at=datetime(2025, 1, 1, tzinfo=UTC),
    )

    assert decision.action == "needs_review"
    assert "unclear" in decision.reason


def test_related_candidates_with_separate_validity_periods_are_not_counterevidence(tmp_path):
    candidate = boolean_candidate(validity=interval("2020-01-01", "2021-01-01"))
    counter = boolean_candidate(
        polarity="negative",
        validity=interval("2021-01-01", "2022-01-01"),
        evidence_prefix="counter",
    )
    repository = CandidateRepository(tmp_path / "candidates")
    repository.save(counter)

    decision = PromotionPolicy().evaluate(
        candidate,
        related_candidates=repository.related_candidates(candidate),
        active_knowledge=active_knowledge(),
        evaluated_at=datetime(2025, 1, 1, tzinfo=UTC),
    )

    assert decision.action == "promote"


def test_relation_cardinality_controls_active_object_conflicts():
    first = Assertion(
        subject="honeybee", predicate="eats", object=EntityValue(entity_id="flower")
    )
    second = Assertion(
        subject="honeybee", predicate="eats", object=EntityValue(entity_id="nectar")
    )
    assert _compare_assertions(first, second, "one") == "conflict"
    assert _compare_assertions(first, second, "many") == "separate"

    decisions = {}
    for cardinality in ("one", "many"):
        kg = KnowledgeGraph(
            concepts={
                "animal": Concept(id="animal", label="Animal"),
                "food": Concept(id="food", label="Food"),
            },
            properties={
                "eats": Property(
                    id="eats",
                    label="Eats",
                    object_type="entity",
                    object_types=["food"],
                    cardinality=cardinality,
                )
            },
            entities={
                "honeybee": Entity(id="honeybee", labels=["Honeybee"], instanceOf="animal"),
                "flower": Entity(id="flower", labels=["Flower"], instanceOf="food"),
                "nectar": Entity(id="nectar", labels=["Nectar"], instanceOf="food"),
            },
            assertions=[first],
        )
        candidate = KnowledgeCandidate(
            claim=KnowledgeClaim(assertion=second, domain="biology"),
            evidence=[
                Evidence(
                    work_id=f"nectar-study-{index}",
                    title=f"Nectar study {index}",
                    url=f"https://example.org/nectar/{index}",
                    excerpt="Honeybees eat nectar.",
                    verified_metadata=verified_metadata(f"nectar-study-{index}"),
                )
                for index in (1, 2)
            ],
        )
        decisions[cardinality] = PromotionPolicy().evaluate(
            candidate,
            active_knowledge=kg,
            evaluated_at=datetime(2025, 1, 1, tzinfo=UTC),
        ).action

    assert decisions == {"one": "conflict", "many": "needs_review"}


def test_unverified_metadata_and_legacy_sts_cannot_contribute_at_a_fixed_time():
    as_of = datetime(2025, 1, 1, tzinfo=UTC)
    verified = Evidence(
        work_id="verified-work",
        title="Verified source",
        url="https://example.org/verified",
        excerpt="Honeybees fly.",
        sts=0.99,
        verified_metadata=verified_metadata("verified-work"),
    )
    future = verified_metadata("future-work").model_copy(
        update={"verified_at": datetime(2026, 1, 2, tzinfo=UTC)}
    )
    incomplete = verified_metadata("incomplete-work").model_copy(
        update={"authors": None, "origin_ids": None}
    )
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="honeybee", predicate="flight_ability", value=True, domain="biology"
        ),
        evidence=[
            verified,
            Evidence(
                work_id="incomplete-work",
                title="Incomplete metadata",
                url="https://example.org/incomplete",
                excerpt="Honeybees fly.",
                sts=1.0,
                verified_metadata=incomplete,
            ),
            Evidence(
                work_id="future-work",
                title="Future metadata",
                url="https://example.org/future",
                excerpt="Honeybees fly.",
                sts=1.0,
                verified_metadata=future,
            ),
            Evidence(
                work_id="unverified-work",
                title="Unverified source",
                url="https://example.org/unverified",
                excerpt="Honeybees fly.",
                peer_reviewed=True,
                sts=1.0,
            ),
        ],
    )
    policy = PromotionPolicy()

    kg = active_knowledge()
    first = policy.evaluate(candidate, active_knowledge=kg, evaluated_at=as_of)
    repeated = policy.evaluate(candidate, active_knowledge=kg, evaluated_at=as_of)
    later = policy.evaluate(
        candidate,
        active_knowledge=kg,
        evaluated_at=datetime(2027, 1, 1, tzinfo=UTC),
    )

    assert first.action == "keep"
    assert first.confidence == round(verified.score_at(as_of), 3)
    assert repeated == first
    assert later.action == "promote"
    assert later.confidence > first.confidence


def test_two_qualified_sources_still_require_verified_peer_review():
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="honeybee", predicate="flight_ability", value=True, domain="biology"
        ),
        evidence=[
            Evidence(
                work_id=f"preprint-{index}",
                title=f"Preprint {index}",
                url=f"https://example.org/preprint/{index}",
                excerpt="Honeybees fly.",
                verified_metadata=verified_metadata(
                    f"preprint-{index}", peer_reviewed=False
                ),
            )
            for index in (1, 2)
        ],
    )

    decision = PromotionPolicy(source_sts_threshold=0.5).evaluate(
        candidate,
        active_knowledge=active_knowledge(),
        evaluated_at=datetime(2025, 1, 1, tzinfo=UTC),
    )

    assert decision.action == "keep"
    assert "peer reviewed" in decision.reason


def test_shared_authors_or_data_origins_do_not_count_as_independent():
    for index, (authors, origins) in enumerate(
        [
            ((["Shared Researcher"], ["Shared Researcher"]), ([], [])),
            ((["Researcher A"], ["Researcher B"]), (["trial:42"], ["trial:42"])),
        ]
    ):
        candidate = KnowledgeCandidate(
            claim=KnowledgeClaim(
                subject="honeybee", predicate="flight_ability", value=True, domain="biology"
            ),
            evidence=[
                Evidence(
                    work_id=f"work-{index}-{source_index}",
                    title=f"Study {source_index}",
                    url=f"https://example.org/{index}/{source_index}",
                    excerpt="Honeybees fly.",
                    verified_metadata=verified_metadata(
                        f"work-{index}-{source_index}",
                        authors=source_authors,
                        origin_ids=source_origins,
                    ),
                )
                for source_index, (source_authors, source_origins) in enumerate(
                    zip(authors, origins, strict=True), start=1
                )
            ],
        )

        decision = PromotionPolicy().evaluate(
            candidate,
            active_knowledge=active_knowledge(),
            evaluated_at=datetime(2025, 1, 1, tzinfo=UTC),
        )

        assert decision.action == "keep"
        assert "independent sources" in decision.reason


def test_wikidata_and_direct_discovery_of_one_work_count_as_one_source():
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="honeybee",
            predicate="flight_ability",
            value=True,
            domain="biology",
        ),
        evidence=[
            Evidence(
                work_id="doi:10.1000/bee",
                source_version="wikidata-2026",
                title="Bee study discovered through Wikidata",
                url="https://doi.org/10.1000/bee",
                published_date="2024-01-01",
                excerpt="Honeybees sustain powered flight.",
                peer_reviewed=True,
                sts=0.90,
                verified_metadata=verified_metadata(
                    "doi:10.1000/bee", version_id="wikidata-2026"
                ),
            ),
            Evidence(
                work_id=" DOI:10.1000/BEE ",
                source_version="publisher-v1",
                title="Bee study found directly",
                url="https://doi.org/10.1000/bee",
                published_date="2024-01-01",
                excerpt="Honeybee workers fly between flowers.",
                peer_reviewed=True,
                sts=0.90,
                verified_metadata=verified_metadata(
                    "doi:10.1000/bee", version_id="publisher-v1"
                ),
            ),
        ],
    )

    decision = PromotionPolicy().evaluate(
        candidate, active_knowledge=active_knowledge()
    )

    assert decision.action == "keep"
    assert decision.confidence < 1.0
    assert "independent sources" in decision.reason


def test_policy_requires_conflict_margin_before_replacing_active_knowledge():
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="honeybee",
            predicate="flight_ability",
            value=False,
            domain="biology",
        ),
        evidence=[
            Evidence(
                work_id=f"doi:10.1000/conflict-{index}",
                title=f"Contrary study {index}",
                url=f"https://doi.org/10.1000/conflict-{index}",
                authors=[f"Author {index}"],
                published_date="2024-01-01",
                excerpt="The active assertion should be reconsidered.",
                peer_reviewed=True,
                sts=score,
                verified_metadata=verified_metadata(
                    f"doi:10.1000/conflict-{index}"
                ),
            )
            for index, score in enumerate((0.80, 0.82), start=1)
        ],
    )
    policy = PromotionPolicy(conflict_margin=0.10)

    kg = active_knowledge()
    unresolved = policy.evaluate(
        candidate, active_knowledge=kg, incumbent_confidence=0.90
    )
    replace = policy.evaluate(candidate, active_knowledge=kg, incumbent_confidence=0.80)

    assert unresolved.action == "conflict"
    assert replace.action == "promote"


def test_growth_run_searches_stages_and_promotes_qualifying_fact(tmp_path):
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="honeybee",
            predicate="flight_ability",
            value=True,
            domain="biology",
        ),
        evidence=[
            Evidence(
                work_id=f"doi:10.1000/bee-{index}",
                title=f"Bee flight {index}",
                url=f"https://doi.org/10.1000/bee-{index}",
                authors=[f"Researcher {index}"],
                published_date="2024-01-01",
                excerpt="Honeybees sustain powered flight.",
                peer_reviewed=True,
                sts=score,
                verified_metadata=verified_metadata(f"doi:10.1000/bee-{index}"),
            )
            for index, score in enumerate((0.80, 0.82), start=1)
        ],
    )

    class Search:
        def search(self, query: str, limit: int) -> list[ScholarPaper]:
            assert query == "honeybee powered flight"
            assert limit == 20
            return [
                ScholarPaper(
                    work_id="doi:10.1000/bee-1",
                    title="Bee flight 1",
                    url="https://doi.org/10.1000/bee-1",
                    snippet="Honeybees sustain powered flight.",
                )
            ]

    class Extractor:
        def extract(
            self, topic: GrowthTopic, papers: list[ScholarPaper]
        ) -> list[KnowledgeCandidate]:
            assert topic.domain == "biology"
            assert len(papers) == 1
            return [candidate]

    class Promoter:
        promoted: list[str] = []

        def promote(
            self, item: KnowledgeCandidate, confidence: float, *, evaluated_at: datetime
        ) -> None:
            self.promoted.append(item.id)

    repository = CandidateRepository(tmp_path / "candidates")
    promoter = Promoter()
    service = GrowthService(
        search=Search(),
        extractor=Extractor(),
        repository=repository,
        promoter=promoter,
        policy=PromotionPolicy(),
        active_knowledge=lambda: active_knowledge(),
    )

    report = service.run(
        [GrowthTopic(query="honeybee powered flight", domain="biology")],
        GrowthConfig(mode="bounded", allowed_domains={"biology"}),
    )

    assert report.queries == 1
    assert report.papers == 1
    assert report.candidates == 1
    assert report.promotions == 1
    assert promoter.promoted == [candidate.id]
    assert repository.get(candidate.id).status == "promoted"


def test_growth_dry_run_reports_without_persisting_or_promoting():
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="honeybee",
            predicate="flight_ability",
            value=True,
            domain="biology",
        ),
        evidence=[
            Evidence(
                work_id=f"doi:10.1000/dry-{index}",
                title=f"Dry run source {index}",
                url=f"https://doi.org/10.1000/dry-{index}",
                authors=[f"Author {index}"],
                published_date="2024-01-01",
                excerpt="Honeybees fly.",
                peer_reviewed=True,
                sts=0.80,
                verified_metadata=verified_metadata(f"doi:10.1000/dry-{index}"),
            )
            for index in (1, 2)
        ],
    )

    class Search:
        def search(self, query: str, limit: int) -> list[ScholarPaper]:
            return []

    class Extractor:
        def extract(
            self, topic: GrowthTopic, papers: list[ScholarPaper]
        ) -> list[KnowledgeCandidate]:
            return [candidate]

    class Repository:
        def merge(self, item: KnowledgeCandidate) -> KnowledgeCandidate:
            return item

        def related_candidates(self, item: KnowledgeCandidate) -> list[KnowledgeCandidate]:
            return []

        def save(self, item: KnowledgeCandidate) -> None:
            raise AssertionError("dry-run must not persist candidates")

    class Promoter:
        def promote(
            self, item: KnowledgeCandidate, confidence: float, *, evaluated_at: datetime
        ) -> None:
            raise AssertionError("dry-run must not mutate the knowledge graph")

    report = GrowthService(
        search=Search(),
        extractor=Extractor(),
        repository=Repository(),
        promoter=Promoter(),
        policy=PromotionPolicy(),
        active_knowledge=lambda: active_knowledge(),
    ).run(
        [GrowthTopic(query="bee flight", domain="biology")],
        GrowthConfig(
            mode="bounded",
            allowed_domains={"biology"},
            dry_run=True,
        ),
    )

    assert report.promotions == 0
    assert report.planned_promotions == 1


def test_evidence_identity_deduplicates_aliases_but_keeps_distinct_passages(tmp_path):
    repository = CandidateRepository(tmp_path / "candidates")
    claim = KnowledgeClaim(
        subject="honeybee", predicate="flight_ability", value=True, domain="biology"
    )
    first = Evidence(
        work_id="DOI:10.1000/BEE",
        title="Bee study",
        url="https://doi.org/10.1000/bee",
        published_date="2024-01-01",
        excerpt="Honeybees  sustain powered flight.",
        sts=0.8,
    )
    same_passage = Evidence(
        work_id="doi:10.1000/bee",
        title="Bee study",
        url="https://doi.org/10.1000/bee",
        published_date="2024-01-01",
        excerpt="Honeybees sustain powered flight.",
        sts=0.8,
    )
    other_passage = Evidence.model_validate(
        {**same_passage.model_dump(), "id": "", "excerpt": "Workers fly between flowers."}
    )

    next_version = Evidence.model_validate(
        {**first.model_dump(), "id": "", "source_version": "2"}
    )
    assert first.id == same_passage.id
    assert first.id != other_passage.id
    assert first.id != next_version.id
    repository.save(KnowledgeCandidate(claim=claim, evidence=[first]))
    restored = repository.save(
        KnowledgeCandidate(claim=claim, evidence=[same_passage, other_passage])
    )
    assert [item.id for item in restored.evidence] == [first.id, other_passage.id]


def test_candidate_identity_keeps_different_conditions_separate():
    base = KnowledgeClaim(
        subject="honeybee",
        predicate="flight_ability",
        value=True,
        domain="biology",
        conditions=[AssertionCondition(key="flight_ability", value=BooleanValue(value=True))],
    )
    same_reordered = KnowledgeClaim(
        assertion=Assertion(
            subject=base.subject,
            predicate=base.predicate,
            object=BooleanValue(value=True),
            conditions=list(reversed(base.conditions)),
        ),
        domain=base.domain,
    )
    different = KnowledgeClaim(
        assertion=Assertion(
            subject=base.subject,
            predicate=base.predicate,
            object=BooleanValue(value=True),
            conditions=[AssertionCondition(
                key="flight_ability", value=BooleanValue(value=False)
            )],
        ),
        domain=base.domain,
    )

    assert KnowledgeCandidate(claim=base).id == KnowledgeCandidate(claim=same_reordered).id
    assert KnowledgeCandidate(claim=base).id != KnowledgeCandidate(claim=different).id
    legacy_claim = KnowledgeClaim(
        subject="honeybee", predicate="flight_ability", value=True, domain="biology"
    )
    assert KnowledgeCandidate(claim=legacy_claim).id == "c93f420ae38dc8832d43"


def test_non_boolean_candidates_require_explicit_review():
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            assertion=Assertion(
                subject="honeybee",
                predicate="eats",
                object=EntityValue(entity_id="flower"),
            ),
            domain="biology",
        ),
        evidence=[
            Evidence(
                work_id=f"work-{index}",
                title=f"Study {index}",
                url=f"https://example.org/{index}",
                published_date="2024-01-01",
                excerpt="A bee eats nectar.",
                peer_reviewed=True,
                sts=0.90,
            )
            for index in (1, 2)
        ],
    )

    assert PromotionPolicy().evaluate(
        candidate, active_knowledge=active_knowledge()
    ).action == "needs_review"


def test_candidate_normalizes_false_boolean_values_to_negative_polarity():
    legacy_negative = KnowledgeClaim(
        subject="honeybee", predicate="flight_ability", value=False, domain="biology"
    )
    canonical_negative = KnowledgeClaim(
        assertion=Assertion(
            subject="honeybee",
            predicate="flight_ability",
            object=BooleanValue(value=False),
        ),
        domain="biology",
    )

    assert canonical_negative.assertion == legacy_negative.assertion


def test_positive_and_negative_assertions_remain_separate_counter_candidates(tmp_path):
    def candidate(value: bool, work_id: str) -> KnowledgeCandidate:
        return KnowledgeCandidate(
            claim=KnowledgeClaim(
                subject="honeybee",
                predicate="flight_ability",
                value=value,
                domain="biology",
            ),
            evidence=[
                Evidence(
                    work_id=work_id,
                    title=work_id,
                    url=f"https://example.org/{work_id}",
                    published_date="2024-01-01",
                    excerpt="Evidence for the candidate assertion.",
                    peer_reviewed=True,
                    sts=0.82,
                    verified_metadata=verified_metadata(work_id),
                )
            ],
        )

    positive = candidate(True, "positive-work")
    negative = candidate(False, "negative-work")
    repository = CandidateRepository(tmp_path / "candidates")
    repository.save(positive)
    repository.save(negative)

    assert positive.id != negative.id
    assert repository.get(positive.id).claim.assertion.polarity == "positive"
    assert repository.get(negative.id).claim.assertion.polarity == "negative"
    related = repository.related_candidates(positive)
    assert [item.claim.value for item in related] == [False]
    assert PromotionPolicy().evaluate(
        positive,
        related_candidates=related,
        active_knowledge=active_knowledge(),
    ).action == "conflict"


def test_candidate_repository_accumulates_independent_evidence_across_runs(tmp_path):
    repository = CandidateRepository(tmp_path / "candidates")
    claim = KnowledgeClaim(
        subject="honeybee",
        predicate="flight_ability",
        value=True,
        domain="biology",
    )
    first = KnowledgeCandidate(
        claim=claim,
        evidence=[
            Evidence(
                work_id="doi:10.1000/first",
                title="First study",
                url="https://doi.org/10.1000/first",
                published_date="2024-01-01",
                excerpt="Honeybees fly.",
                peer_reviewed=True,
                sts=0.80,
            )
        ],
    )
    second = KnowledgeCandidate(
        claim=claim,
        evidence=[
            Evidence(
                work_id="doi:10.1000/second",
                title="Second study",
                url="https://doi.org/10.1000/second",
                published_date="2023-01-01",
                excerpt="Honeybees perform powered flight.",
                peer_reviewed=True,
                sts=0.82,
            )
        ],
    )

    repository.save(first)
    repository.save(second)

    restored = repository.get(first.id)
    assert [item.work_id for item in restored.evidence] == [
        "doi:10.1000/first",
        "doi:10.1000/second",
    ]


def test_dry_run_merges_saved_evidence_without_persisting_and_matches_commit(tmp_path):
    repository = CandidateRepository(tmp_path / "candidates")
    claim = KnowledgeClaim(
        subject="honeybee", predicate="flight_ability", value=True, domain="biology"
    )

    def evidence(work_id: str, sts: float) -> Evidence:
        return Evidence(
            work_id=work_id,
            title=work_id,
            url=f"https://example.org/{work_id}",
            published_date="2024-01-01",
            excerpt=f"Honeybees fly in {work_id}.",
            peer_reviewed=True,
            sts=sts,
            verified_metadata=verified_metadata(work_id),
        )

    first = KnowledgeCandidate(claim=claim, evidence=[evidence("first-work", 0.80)])
    second = KnowledgeCandidate(claim=claim, evidence=[evidence("second-work", 0.82)])
    repository.save(first)
    candidate_path = tmp_path / "candidates" / f"{first.id}.yaml"
    before = candidate_path.read_bytes()

    class Search:
        def search(self, query: str, limit: int) -> list[ScholarPaper]:
            return []

    class Extractor:
        def extract(
            self, topic: GrowthTopic, papers: list[ScholarPaper]
        ) -> list[KnowledgeCandidate]:
            return [second]

    class Promoter:
        promoted: list[str] = []

        def promote(
            self, item: KnowledgeCandidate, confidence: float, *, evaluated_at: datetime
        ) -> None:
            self.promoted.append(item.id)

    promoter = Promoter()
    service = GrowthService(
        search=Search(),
        extractor=Extractor(),
        repository=repository,
        promoter=promoter,
        policy=PromotionPolicy(),
        active_knowledge=lambda: active_knowledge(),
    )
    topic = GrowthTopic(query="bee flight", domain="biology")
    preview = service.run(
        [topic], GrowthConfig(allowed_domains={"biology"}, dry_run=True)
    )

    assert preview.promotions == 0
    assert preview.planned_promotions == 1
    assert candidate_path.read_bytes() == before
    assert len(repository.get(first.id).evidence) == 1

    committed = service.run(
        [topic], GrowthConfig(allowed_domains={"biology"}, dry_run=False)
    )
    assert committed.promotions == preview.planned_promotions
    assert promoter.promoted == [first.id]
    assert len(repository.get(first.id).evidence) == 2


def test_growth_promotes_when_a_later_run_completes_the_evidence_set(tmp_path):
    claim = KnowledgeClaim(
        subject="honeybee",
        predicate="flight_ability",
        value=True,
        domain="biology",
    )

    class Search:
        def search(self, query: str, limit: int) -> list[ScholarPaper]:
            return []

    class Extractor:
        calls = 0

        def extract(
            self, topic: GrowthTopic, papers: list[ScholarPaper]
        ) -> list[KnowledgeCandidate]:
            self.calls += 1
            index = self.calls
            return [
                KnowledgeCandidate(
                    claim=claim,
                    evidence=[
                        Evidence(
                            work_id=f"doi:10.1000/later-{index}",
                            title=f"Study {index}",
                            url=f"https://doi.org/10.1000/later-{index}",
                            published_date="2024-01-01",
                            excerpt="Honeybees fly.",
                            peer_reviewed=True,
                            sts=0.80,
                            verified_metadata=verified_metadata(
                                f"doi:10.1000/later-{index}"
                            ),
                        )
                    ],
                )
            ]

    class Promoter:
        promoted: list[str] = []

        def promote(
            self, item: KnowledgeCandidate, confidence: float, *, evaluated_at: datetime
        ) -> None:
            self.promoted.append(item.id)

    promoter = Promoter()
    service = GrowthService(
        search=Search(),
        extractor=Extractor(),
        repository=CandidateRepository(tmp_path / "candidates"),
        promoter=promoter,
        policy=PromotionPolicy(),
        active_knowledge=lambda: active_knowledge(),
    )
    topic = GrowthTopic(query="bee flight", domain="biology")
    config = GrowthConfig(mode="bounded", allowed_domains={"biology"})

    first = service.run([topic], config)
    second = service.run([topic], config)

    assert first.promotions == 0
    assert second.promotions == 1
    assert len(promoter.promoted) == 1


def test_serper_search_returns_linked_publications_from_scholar_results():
    class Response:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "organic": [
                    {
                        "title": "Honeybee powered flight",
                        "link": "https://doi.org/10.1234/BEE.1",
                        "publicationInfo": "A Researcher - Journal of Bees, 2024",
                        "snippet": "Honeybees sustain powered flight.",
                        "year": 2024,
                        "citedBy": 123,
                    }
                ]
            }

    class Session:
        def post(self, url: str, **kwargs) -> Response:
            return Response()

    papers = SerperScholarSearch(api_key="test-key", session=Session()).search(
        "honeybee powered flight", limit=5
    )

    assert papers == [
        ScholarPaper(
            work_id="doi:10.1234/bee.1",
            title="Honeybee powered flight",
            url="https://doi.org/10.1234/BEE.1",
            snippet="Honeybees sustain powered flight.",
            publication_info="A Researcher - Journal of Bees, 2024",
            year=2024,
            citations=123,
        )
    ]


def test_openai_extractor_returns_linked_candidates_without_deciding_promotion():
    class Completions:
        def create(self, **kwargs):
            message = type(
                "Message",
                (),
                {
                    "content": """{
                      "claims": [{
                        "subject": "honeybee",
                        "predicate": "flight_ability",
                        "value": true,
                        "kind": "fact",
                        "evidence": [{
                          "paper_index": 0,
                          "excerpt": "Honeybees sustain powered flight.",
                          "peer_reviewed": true,
                          "authors": ["Ada Researcher"],
                          "venue": "Journal of Bees",
                          "published_date": "2024-01-01"
                        }]
                      }]
                    }"""
                },
            )()
            return type("Response", (), {"choices": [type("Choice", (), {"message": message})()]})()

    client = type(
        "Client",
        (),
        {"chat": type("Chat", (), {"completions": Completions()})()},
    )()
    paper = ScholarPaper(
        work_id="doi:10.1234/bee.1",
        title="Honeybee powered flight",
        url="https://doi.org/10.1234/BEE.1",
        snippet="Honeybees sustain powered flight.",
        publication_info="A Researcher - Journal of Bees, 2024",
        year=2024,
        citations=500,
    )

    workspace = ContextWorkspace(
        id="context_biology", question="How do honeybees fly?", kg_version="kg_v1"
    )
    candidates = OpenAIClaimExtractor(client=client).extract(
        GrowthTopic(query="honeybee powered flight", domain="biology"),
        [paper],
        context_workspace=workspace,
    )

    assert len(candidates) == 1
    assert candidates[0].claim == KnowledgeClaim(
        subject="honeybee",
        predicate="flight_ability",
        value=True,
        domain="biology",
    )
    assert candidates[0].evidence[0].url == "https://doi.org/10.1234/BEE.1"
    assert candidates[0].evidence[0].verified_metadata is None
    assert candidates[0].evidence[0].sts is None
    assert candidates[0].evidence[0].context_id == workspace.id
    without_workspace = PromotionPolicy().evaluate(
        candidates[0], active_knowledge=active_knowledge()
    )
    with_workspace = PromotionPolicy().evaluate(
        candidates[0], active_knowledge=active_knowledge(), context_workspace=workspace
    )
    assert with_workspace.action == without_workspace.action == "keep"
    assert with_workspace.confidence == without_workspace.confidence
    assert with_workspace.context_id == workspace.id
    assert candidates[0].status == "pending"


def test_policy_keeps_opposing_publications_visible_as_a_conflict():
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="honeybee",
            predicate="flight_ability",
            value=True,
            domain="biology",
        ),
        evidence=[
            Evidence(
                work_id="doi:10.1000/support",
                title="Supporting study",
                url="https://doi.org/10.1000/support",
                published_date="2024-01-01",
                excerpt="Honeybees sustain powered flight.",
                peer_reviewed=True,
                sts=0.80,
                stance="support",
                verified_metadata=verified_metadata("doi:10.1000/support"),
            ),
            Evidence(
                work_id="doi:10.1000/contradict",
                title="Contradicting study",
                url="https://doi.org/10.1000/contradict",
                published_date="2024-01-01",
                excerpt="The claim was not reproduced.",
                peer_reviewed=True,
                sts=0.82,
                stance="contradict",
                verified_metadata=verified_metadata("doi:10.1000/contradict"),
            ),
        ],
    )

    decision = PromotionPolicy(conflict_margin=0.10).evaluate(
        candidate, active_knowledge=active_knowledge()
    )

    assert decision.action == "conflict"


def test_policy_keeps_both_stances_from_one_work_visible_as_conflict():
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="honeybee", predicate="flight_ability", value=True, domain="biology"
        ),
        evidence=[
            Evidence(
                work_id="same-work",
                title="Conflicting passages",
                url="https://example.org/same-work",
                published_date="2024-01-01",
                excerpt="One passage supports; another contradicts.",
                peer_reviewed=True,
                sts=0.82,
                stance="support",
                verified_metadata=verified_metadata("same-work"),
            ),
            Evidence(
                work_id="same-work",
                title="Conflicting passages",
                url="https://example.org/same-work",
                published_date="2024-01-01",
                excerpt="The second passage contradicts the claim.",
                peer_reviewed=True,
                sts=0.80,
                stance="contradict",
                verified_metadata=verified_metadata("same-work"),
            ),
        ],
    )

    assert PromotionPolicy().evaluate(
        candidate, active_knowledge=active_knowledge()
    ).action == "conflict"


def test_yaml_promoter_makes_linked_fact_loadable_from_its_domain_bundle(tmp_path):
    domain = tmp_path / "datasets" / "biology"
    domain.mkdir(parents=True)
    (domain / "concepts.yaml").write_text(
        yaml.safe_dump([{"id": "insect", "label": "Insect"}]), encoding="utf-8"
    )
    (domain / "properties.yaml").write_text(
        yaml.safe_dump([{"id": "flight_ability", "label": "flight ability"}]),
        encoding="utf-8",
    )
    (domain / "entities.yaml").write_text(
        yaml.safe_dump(
            [{"id": "honeybee", "labels": ["Honeybee"], "instanceOf": "insect"}]
        ),
        encoding="utf-8",
    )
    (domain / "sources.yaml").write_text("[]\n", encoding="utf-8")
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="honeybee",
            predicate="flight_ability",
            value=True,
            domain="biology",
        ),
        evidence=[
            Evidence(
                work_id=f"doi:10.1000/promote-{index}",
                title=f"Promoted source {index}",
                url=f"https://doi.org/10.1000/promote-{index}",
                authors=[f"Author {index}"],
                venue="Journal of Bees",
                published_date="2024-01-01",
                excerpt="Honeybees fly.",
                peer_reviewed=True,
                sts=score,
                verified_metadata=verified_metadata(f"doi:10.1000/promote-{index}"),
            )
            for index, score in enumerate((0.80, 0.82), start=1)
        ],
    )

    YamlFactPromoter(tmp_path).promote(candidate, confidence=0.964)

    kg = load_kg(tmp_path)
    assertions = kg.entities["honeybee"].hasProperty
    assert [assertion.property for assertion in assertions] == [
        "flight_ability",
        "flight_ability",
    ]
    assert len(kg.sources) == 2
    assert {source.url for source in kg.sources.values()} == {
        "https://example.org/publication/doi:10.1000/promote-1",
        "https://example.org/publication/doi:10.1000/promote-2",
    }


def test_growth_cli_exposes_modes_budgets_and_dry_run(capsys):
    try:
        main(["--help"])
    except SystemExit as exc:
        assert exc.code == 0

    help_text = capsys.readouterr().out
    assert "--mode {bounded,open}" in help_text
    assert "--dry-run" in help_text
    assert "--reward-preview" in help_text
    assert "--max-queries" in help_text
    assert "--max-papers" in help_text
    assert "--max-promotions" in help_text


def test_dry_run_respects_the_planned_promotion_budget():
    def candidate(index: int) -> KnowledgeCandidate:
        return KnowledgeCandidate(
            claim=KnowledgeClaim(
                subject=f"bee_{index}",
                predicate="flight_ability",
                value=True,
                domain="biology",
            ),
            evidence=[
                Evidence(
                    work_id=f"doi:10.1000/{index}-{source}",
                    title=f"Study {index}-{source}",
                    url=f"https://doi.org/10.1000/{index}-{source}",
                    published_date="2024-01-01",
                    excerpt="Bees fly.",
                    peer_reviewed=True,
                    sts=0.80,
                    verified_metadata=verified_metadata(
                        f"doi:10.1000/{index}-{source}"
                    ),
                )
                for source in (1, 2)
            ],
        )

    class Search:
        def search(self, query: str, limit: int) -> list[ScholarPaper]:
            return []

    class Extractor:
        def extract(
            self, topic: GrowthTopic, papers: list[ScholarPaper]
        ) -> list[KnowledgeCandidate]:
            return [candidate(index) for index in (1, 2, 3)]

    class NeverMutate:
        def merge(self, item: KnowledgeCandidate) -> KnowledgeCandidate:
            return item

        def related_candidates(self, item: KnowledgeCandidate) -> list[KnowledgeCandidate]:
            return []

        def save(self, item: KnowledgeCandidate):
            raise AssertionError("dry-run must not save")

        def promote(
            self, item: KnowledgeCandidate, confidence: float, *, evaluated_at: datetime
        ):
            raise AssertionError("dry-run must not promote")

    boundary = NeverMutate()
    report = GrowthService(
        search=Search(),
        extractor=Extractor(),
        repository=boundary,
        promoter=boundary,
        policy=PromotionPolicy(),
        active_knowledge=lambda: active_knowledge(("bee_1", "bee_2", "bee_3")),
    ).run(
        [GrowthTopic(query="bees", domain="biology")],
        GrowthConfig(
            mode="bounded",
            allowed_domains={"biology"},
            max_promotions=1,
            dry_run=True,
        ),
    )

    assert report.planned_promotions == 1


def test_decision_batch_validates_new_entity_and_dependent_fact(tmp_path):
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            assertion=Assertion(
                subject="new_bee",
                predicate="flight_ability",
                object=BooleanValue(value=True),
            ),
            domain="biology",
        )
    )
    repository = CandidateRepository(tmp_path / "candidates")
    repository.save(candidate)
    batch = DecisionBatch.from_candidates(
        [candidate],
        entity_proposals=[
            EntityProposal(id="new_bee", label="New bee", concept_ids=["animal"])
        ],
        reason="Review the new entity and its directly dependent fact.",
    )
    service = DecisionBatchService(
        repository=repository,
        active_knowledge=active_knowledge,
    )

    staged = service.stage(batch)

    assert staged.id == batch.id
    assert repository.get_decision_batch(batch.id) == batch


def test_decision_batch_rejects_missing_dependencies(tmp_path):
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="new_bee",
            predicate="flight_ability",
            value=True,
            domain="biology",
        ),
        depends_on=["missing-candidate"],
    )
    repository = CandidateRepository(tmp_path / "candidates")
    repository.save(candidate)
    batch = DecisionBatch.from_candidates(
        [candidate],
        entity_proposals=[
            EntityProposal(id="new_bee", label="New bee", concept_ids=["animal"])
        ],
        reason="This batch intentionally has a broken dependency.",
    )

    with pytest.raises(ValueError, match="unknown dependency"):
        DecisionBatchService(
            repository=repository,
            active_knowledge=active_knowledge,
        ).stage(batch)


def test_review_requires_explicit_approval_and_keeps_conflict_audited(tmp_path):
    candidate = boolean_candidate()
    repository = CandidateRepository(tmp_path / "candidates")
    repository.save(candidate)
    batch = DecisionBatch.from_candidates(
        [candidate], reason="Record the conflict for human review."
    )
    service = DecisionBatchService(
        repository=repository,
        active_knowledge=active_knowledge,
    )

    with pytest.raises(ValueError):
        ReviewDecision(
            batch_id=batch.id,
            decision="conflict",
            reviewer="reviewer",
            reason="The two sides need an explicit conflict decision.",
            candidate_ids=[candidate.id],
        )

    review = ReviewDecision(
        batch_id=batch.id,
        decision="conflict",
        approved=True,
        reviewer="reviewer",
        reason="Both evidence sides remain visible and unresolved.",
        candidate_ids=[candidate.id],
    )
    service.record_review(batch, review)

    assert repository.get_review_decision(review.id) == review
    assert repository.get(candidate.id).status == "conflict"


def test_ontology_review_is_explicit_and_source_withdrawal_does_not_invent_negation(tmp_path):
    repository = CandidateRepository(tmp_path / "candidates")
    ontology_batch = DecisionBatch(
        ontology_proposals=[
            OntologyProposal(
                id="new_relation",
                kind="property",
                domain="biology",
                payload={"label": "New relation", "object_type": "boolean"},
            )
        ],
        reason="A new relation needs separate ontology approval.",
    )
    service = DecisionBatchService(
        repository=repository,
        active_knowledge=active_knowledge,
    )
    service.stage(ontology_batch)
    review = ReviewDecision(
        batch_id=ontology_batch.id,
        decision="ontology_change",
        approved=True,
        reviewer="ontology-reviewer",
        reason="The relation is explicitly approved for a later publication batch.",
        ontology_ids=["new_relation"],
    )
    service.record_review(ontology_batch, review)

    candidate = boolean_candidate()
    withdrawn = {item.id for item in candidate.evidence}
    decision = service.recheck_after_source_withdrawal(
        candidate,
        withdrawn,
        evaluated_at=datetime(2025, 1, 1, tzinfo=UTC),
    )

    assert repository.get_review_decision(review.id) == review
    assert decision.action == "keep"
    assert "negative" not in decision.reason.lower()


def test_growth_report_tracks_model_version_and_claim_budget():
    candidates = [boolean_candidate(evidence_prefix=f"budget-{index}") for index in (1, 2)]

    class Search:
        def search(self, query: str, limit: int) -> list[ScholarPaper]:
            return []

    class Extractor:
        model = "gpt-test"

        def extract(self, topic, papers, *, kg_context=None):
            return candidates

    class Repository:
        def merge(self, item):
            return item

        def related_candidates(self, item):
            return []

        def save(self, item):
            raise AssertionError("dry-run must not save")

    report = GrowthService(
        search=Search(),
        extractor=Extractor(),
        repository=Repository(),
        promoter=object(),
        policy=PromotionPolicy(),
        active_knowledge=active_knowledge,
        version_provider=lambda: "kg-test-v1",
    ).run(
        [GrowthTopic(query="bee flight", domain="biology")],
        GrowthConfig(
            mode="bounded",
            allowed_domains={"biology"},
            dry_run=True,
            max_claims=1,
        ),
    )

    assert report.model_version == "gpt-test"
    assert report.source_version == "kg-test-v1"
    assert report.published_version == "kg-test-v1"
    assert report.candidates == 1
    assert "claim budget exhausted" in report.errors


def _staged_fixture(root) -> None:
    ontology = root / "ontology"
    ontology.mkdir(parents=True)
    (ontology / "concepts.yaml").write_text(
        yaml.safe_dump([{"id": "animal", "label": "Animal"}]),
        encoding="utf-8",
    )
    (ontology / "properties.yaml").write_text(
        yaml.safe_dump([{"id": "flight_ability", "label": "Flight ability"}]),
        encoding="utf-8",
    )
    (ontology / "sources.yaml").write_text("[]\n", encoding="utf-8")
    domain = root / "datasets" / "biology"
    domain.mkdir(parents=True)
    (domain / "entities.yaml").write_text(
        yaml.safe_dump(
            [{"id": "honeybee", "labels": ["Honeybee"], "instanceOf": "animal"}]
        ),
        encoding="utf-8",
    )
    (domain / "sources.yaml").write_text("[]\n", encoding="utf-8")


def test_growth_cli_uses_grounder_kg_context_and_gates_snippets(
    tmp_path, monkeypatch, capsys
):
    import json

    from m1.ir import GroundedTerm

    _staged_fixture(tmp_path)
    monkeypatch.setenv("SERPER_API_KEY", "test-serper")
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai")
    monkeypatch.delenv("LOGOS_ENABLE_DOCUMENT_FETCH", raising=False)

    captured: dict[str, object] = {}

    class FakeGrounder:
        def __init__(self, root):
            captured["grounder_root"] = root

        def ground(self, surface, config=None, context=None, context_workspace=None):
            node_type = getattr(config, "node_type_filter", None)
            if node_type == "entity" and "bee" in surface.lower():
                return GroundedTerm(
                    surface=surface, symbol_id="honeybee", node_type="entity", confidence=1.0
                )
            if node_type == "property" and "flight" in surface.lower():
                return GroundedTerm(
                    surface=surface,
                    symbol_id="flight_ability",
                    node_type="property",
                    confidence=1.0,
                )
            return GroundedTerm(surface=surface, symbol_id=None, node_type=None, confidence=0.0)

    class FakeSearch:
        def __init__(self, *, api_key):
            captured["serper_key"] = api_key

        def search(self, query, limit):
            return [
                ScholarPaper(
                    work_id="doi:10.1000/snippet-only",
                    title="Honeybee flight snippet",
                    url="https://www.ncbi.nlm.nih.gov/pmc/articles/PMC1/",
                    snippet="Honeybees fly cleanly.",
                )
            ]

    class FakeExtractor:
        model = "gpt-test-cli"

        def __init__(self, *, api_key, model="gpt-4o-mini", grounder=None):
            captured["extractor_grounder"] = grounder

        def extract(self, topic, papers, *, kg_context=None, context_workspace=None):
            captured["kg_context"] = kg_context
            captured["papers"] = papers
            return [
                KnowledgeCandidate(
                    claim=KnowledgeClaim(
                        subject="honeybee",
                        predicate="flight_ability",
                        value=True,
                        domain="biology",
                    ),
                    evidence=[
                        Evidence(
                            work_id=papers[0].work_id,
                            title=papers[0].title,
                            url=papers[0].url,
                            excerpt=papers[0].snippet,
                        )
                    ],
                )
            ]

    monkeypatch.setattr("m1.grounder.Grounder", FakeGrounder)
    monkeypatch.setattr("orchestrator.knowledge_growth.SerperScholarSearch", FakeSearch)
    monkeypatch.setattr("orchestrator.knowledge_growth.OpenAIClaimExtractor", FakeExtractor)

    exit_code = main(
        [
            "--project-root",
            str(tmp_path),
            "--topic",
            "honeybee flight",
            "--domain",
            "biology",
            "--mode",
            "bounded",
            "--allowed-domain",
            "biology",
            "--dry-run",
        ]
    )

    assert exit_code == 0
    report = json.loads(capsys.readouterr().out)
    assert isinstance(captured["extractor_grounder"], FakeGrounder)
    assert captured["grounder_root"] == tmp_path.resolve()
    assert any(node["id"] == "honeybee" for node in captured["kg_context"])
    assert captured["papers"][0].document is None
    assert report["context_nodes"] >= 1
    assert report["documents"] == 0
    assert report["promotions"] == 0
    assert report["planned_promotions"] == 0


def test_growth_cli_fetch_documents_loads_allowlisted_document_without_promoting_unverified(
    tmp_path, monkeypatch, capsys
):
    import json

    from orchestrator.publications import DocumentFetchResult, PublicationDocument

    _staged_fixture(tmp_path)
    monkeypatch.setenv("SERPER_API_KEY", "test-serper")
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai")
    monkeypatch.delenv("LOGOS_ENABLE_DOCUMENT_FETCH", raising=False)

    doc = PublicationDocument(
        canonical_work_id="doi:10.1000/oa-1",
        source_url="https://www.ncbi.nlm.nih.gov/pmc/articles/PMC1/",
        provider="pmc",
        access_mode="open_access",
        retrieved_at=datetime(2025, 1, 1, tzinfo=UTC),
        text_type="full_text",
        text="Honeybees sustain powered flight across foraging distances.",
    )
    fetch_calls: list[str] = []

    def fake_fetch(url, *, canonical_work_id, config):
        fetch_calls.append(url)
        return DocumentFetchResult(document=doc)

    class FakeSearch:
        def __init__(self, *, api_key):
            pass

        def search(self, query, limit):
            return [
                ScholarPaper(
                    work_id="doi:10.1000/oa-1",
                    title="OA honeybee study",
                    url="https://www.ncbi.nlm.nih.gov/pmc/articles/PMC1/",
                    snippet="Honeybees sustain powered flight.",
                )
            ]

    class FakeExtractor:
        model = "gpt-test-oa"

        def __init__(self, *, api_key, model="gpt-4o-mini", grounder=None):
            pass

        def extract(self, topic, papers, *, kg_context=None, context_workspace=None):
            paper = papers[0]
            assert paper.document is not None
            return [
                KnowledgeCandidate(
                    claim=KnowledgeClaim(
                        subject="honeybee",
                        predicate="flight_ability",
                        value=True,
                        domain="biology",
                    ),
                    evidence=[
                        Evidence(
                            work_id=paper.work_id,
                            title=paper.title,
                            url=paper.url,
                            excerpt=paper.document.text,
                            document_id=paper.document.document_id,
                            passage_start=0,
                            passage_end=len(paper.document.text),
                        )
                    ],
                )
            ]

    class FakeGrounder:
        def __init__(self, root):
            self.root = root

        def ground(self, surface, config=None, context=None, context_workspace=None):
            from m1.ir import GroundedTerm

            return GroundedTerm(surface=surface, symbol_id=None, node_type=None, confidence=0.0)

    monkeypatch.setattr("m1.grounder.Grounder", FakeGrounder)
    monkeypatch.setattr("orchestrator.publications.fetch_publication", fake_fetch)
    monkeypatch.setattr("orchestrator.knowledge_growth.SerperScholarSearch", FakeSearch)
    monkeypatch.setattr("orchestrator.knowledge_growth.OpenAIClaimExtractor", FakeExtractor)

    exit_code = main(
        [
            "--project-root",
            str(tmp_path),
            "--topic",
            "honeybee flight",
            "--domain",
            "biology",
            "--mode",
            "bounded",
            "--allowed-domain",
            "biology",
            "--fetch-documents",
            "--dry-run",
        ]
    )

    assert exit_code == 0
    report = json.loads(capsys.readouterr().out)
    assert fetch_calls == ["https://www.ncbi.nlm.nih.gov/pmc/articles/PMC1/"]
    assert report["documents"] == 1
    assert report["evidence_mappings"][0]["document_id"] == doc.document_id
    assert report["evidence_mappings"][0]["content_sha256"] == doc.content_sha256
    assert report["promotions"] == 0
    assert report["planned_promotions"] == 0


def test_document_loader_falls_back_to_europe_pmc_on_challenge(monkeypatch):
    from orchestrator.knowledge_growth import _build_document_loader
    from orchestrator.publications import DocumentFetchResult, PublicationDocument

    calls: list[tuple[str, str]] = []
    xml_doc = PublicationDocument(
        canonical_work_id="title:0bff7cc5652de15db24d",
        source_url="https://www.ebi.ac.uk/europepmc/webservices/rest/PMC5666277/fullTextXML",
        provider="www.ebi.ac.uk",
        access_mode="open_access",
        retrieved_at=datetime(2025, 1, 1, tzinfo=UTC),
        text_type="jats_xml",
        text="Flightless ratites evolved independently multiple times.",
    )

    def fake_fetch(url, *, canonical_work_id, text_type="abstract", config=None, session=None):
        calls.append((url, text_type))
        if "pmc.ncbi.nlm.nih.gov" in url:
            return DocumentFetchResult(reason="publication appears to be an access-challenge page")
        if "www.ebi.ac.uk/europepmc/webservices/rest/PMC5666277/fullTextXML" in url:
            return DocumentFetchResult(document=xml_doc)
        raise AssertionError(f"unexpected URL: {url}")

    monkeypatch.setattr("orchestrator.publications.fetch_publication", fake_fetch)
    loader = _build_document_loader(enable_fetch=True)
    assert loader is not None

    loaded = loader(
        ScholarPaper(
            work_id="title:0bff7cc5652de15db24d",
            title="Evolution of flightless birds",
            url="https://pmc.ncbi.nlm.nih.gov/articles/PMC5666277/",
            snippet="Flightless ratites...",
        )
    )
    assert loaded == xml_doc
    assert calls == [
        ("https://pmc.ncbi.nlm.nih.gov/articles/PMC5666277/", "abstract"),
        ("https://www.ebi.ac.uk/europepmc/webservices/rest/PMC5666277/fullTextXML", "jats_xml"),
    ]


def test_growth_service_staged_promotion_publishes_version_grounder_and_query_assertions(
    tmp_path,
):
    from m1.grounder import Grounder, GrounderConfig
    from m3.build import build
    from m3.query import query_assertions
    from m3.runtime import published_version

    _staged_fixture(tmp_path)
    build(tmp_path)
    before_version = published_version(tmp_path)
    assert before_version is not None

    candidate = boolean_candidate()

    class Search:
        def search(self, query, limit):
            return []

    class Extractor:
        def extract(self, topic, papers, *, kg_context=None):
            return [candidate]

    service = GrowthService(
        search=Search(),
        extractor=Extractor(),
        repository=CandidateRepository(tmp_path / "candidates"),
        promoter=YamlFactPromoter(tmp_path),
        policy=PromotionPolicy(),
        active_knowledge=lambda: load_kg(tmp_path),
        version_provider=lambda: published_version(tmp_path),
    )

    report = service.run(
        [GrowthTopic(query="honeybee flight", domain="biology")],
        GrowthConfig(mode="bounded", allowed_domains={"biology"}),
    )

    assert report.promotions == 1
    assert report.source_version == before_version
    assert report.published_version is not None
    assert report.published_version != before_version
    assert published_version(tmp_path) == report.published_version

    kg = load_kg(tmp_path)
    answer = query_assertions(kg, subject="honeybee", predicate="flight_ability")
    assert answer.truth_status == "confirmed"
    assert answer.holds is True
    assert len(answer.positive_assertions) == 1
    assert len(answer.positive_assertions[0].evidence_ids) == 2

    grounded = Grounder(tmp_path).ground(
        "honeybee", GrounderConfig(node_type_filter="entity")
    )
    assert grounded.symbol_id == "honeybee"

    hook_calls: list[str] = []

    class HookPublisher:
        def __init__(self, root):
            hook_calls.append(f"init:{root == tmp_path.resolve()}")

        def publish(self, artifacts, *, candidate_statuses, status_updater):
            hook_calls.append(f"publish:{artifacts['marker']}:{candidate_statuses}")

    def hook_stage_builder(root, *, source_root):
        hook_calls.append("stage")
        return {"marker": "hook-artifacts", "source_root": source_root}

    YamlFactPromoter(
        tmp_path,
        stage_builder=hook_stage_builder,
        publisher_factory=HookPublisher,
    ).promote(candidate, confidence=0.96)
    assert hook_calls[:2] == ["stage", "init:True"]
    assert f"'{candidate.id}': 'promoted'" in hook_calls[2]


def test_review_cli_lists_validates_and_publishes_entity_and_ontology_proposals(
    tmp_path, monkeypatch, capsys
):
    import json

    from m1.grounder import Grounder, GrounderConfig
    from m3.build import build
    from m3.runtime import published_version
    from orchestrator.pipeline import Orchestrator

    _staged_fixture(tmp_path)
    build(tmp_path)
    capsys.readouterr()
    before_version = published_version(tmp_path)

    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            assertion=Assertion(
                subject="leafcutter_bee",
                predicate="builds_nests",
                object=BooleanValue(value=True),
            ),
            domain="biology",
        ),
        status="needs_review",
    )
    repository = CandidateRepository(tmp_path / "candidates")
    repository.save(candidate)
    batch = DecisionBatch.from_candidates(
        [candidate],
        entity_proposals=[
            EntityProposal(
                id="leafcutter_bee",
                label="Leafcutter bee",
                aliases=["Blattschneiderbiene"],
                concept_ids=["animal"],
            )
        ],
        ontology_proposals=[
            OntologyProposal(
                id="builds_nests",
                kind="property",
                domain="biology",
                payload={"label": "builds nests", "object_type": "boolean"},
            )
        ],
        reason="Add leafcutter bee and nest-building relation after human review.",
    )
    service = DecisionBatchService(
        repository=repository,
        active_knowledge=lambda: load_kg(tmp_path),
        project_root=tmp_path,
    )
    service.stage(batch)

    # 1. Inspect staged review queue via CLI
    assert main(["review", "list", "--project-root", str(tmp_path)]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert [item["id"] for item in listed["candidates"]] == [candidate.id]
    assert [item["id"] for item in listed["decision_batches"]] == [batch.id]

    # 2. Unapproved review must be rejected without writing anything
    unapproved_exit = main(
        [
            "review",
            "approve",
            "--project-root",
            str(tmp_path),
            "--batch",
            batch.id,
            "--decision",
            "ontology_change",
            "--reviewer",
            "curator",
            "--reason",
            "Missing --approve flag must fail.",
            "--candidate-id",
            candidate.id,
            "--ontology-id",
            "builds_nests",
        ]
    )
    assert unapproved_exit == 2
    capsys.readouterr()
    assert "leafcutter_bee" not in load_kg(tmp_path).entities

    # 3. Broken cross-reference batch must be rejected without writing
    broken_batch = DecisionBatch(
        candidate_ids=[candidate.id],
        entity_proposals=[
            EntityProposal(id="ghost_bee", label="Ghost bee", concept_ids=["unknown_concept"])
        ],
        reason="Invalid concept reference",
    )
    with pytest.raises(ValueError, match="unknown concept"):
        service.approve_and_publish(
            broken_batch,
            ReviewDecision(
                batch_id=broken_batch.id,
                decision="ontology_change",
                approved=True,
                reviewer="curator",
                reason="Cannot approve broken references.",
                candidate_ids=[candidate.id],
            ),
        )
    assert "ghost_bee" not in load_kg(tmp_path).entities

    # 4. Explicit approval via CLI publishes YAML + runtime indexes atomically
    approved_exit = main(
        [
            "review",
            "approve",
            "--project-root",
            str(tmp_path),
            "--batch",
            batch.id,
            "--decision",
            "ontology_change",
            "--reviewer",
            "curator",
            "--reason",
            "Verified taxonomy and nest-building behavior.",
            "--approve",
            "--candidate-id",
            candidate.id,
            "--ontology-id",
            "builds_nests",
        ]
    )
    assert approved_exit == 0
    published = json.loads(capsys.readouterr().out)
    assert published["applied"] is True
    assert published["published_version"] != before_version
    assert repository.get(candidate.id).status == "promoted"

    kg = load_kg(tmp_path)
    assert "leafcutter_bee" in kg.entities
    assert "builds_nests" in kg.properties

    grounder = Grounder(tmp_path)
    entity_hit = grounder.ground("Blattschneiderbiene", GrounderConfig(node_type_filter="entity"))
    prop_hit = grounder.ground("builds nests", GrounderConfig(node_type_filter="property"))
    assert entity_hit.symbol_id == "leafcutter_bee"
    assert prop_hit.symbol_id == "builds_nests"

    from m3 import tools
    from m3.runtime import invalidate_runtime_caches

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr("m3.tools._project_root", lambda: tmp_path)
    monkeypatch.setattr("orchestrator.pipeline._project_root", lambda: tmp_path)
    monkeypatch.setattr(
        "orchestrator.pipeline._default_orchestrator",
        lambda: Orchestrator(grounder=grounder),
    )
    monkeypatch.setattr(
        "orchestrator.context_workspace.default_workspace_dir",
        lambda: tmp_path / "workspaces",
    )
    invalidate_runtime_caches()
    response = tools.ask_with_context("Does Blattschneiderbiene builds nests?")
    assert response["ok"] is True, response
    assert response["truth_status"] == "confirmed"
    assert response["holds"] is True
    invalidate_runtime_caches()


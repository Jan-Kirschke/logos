"""Opt-in live check against real Scholar results and OpenAI extraction.

Run explicitly:
    RUN_LIVE_SCHOLAR=1 uv run pytest -q orchestrator/test_live_scholar.py

The service runs in dry-run mode, so it neither creates candidates nor mutates
the canonical knowledge graph.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from m3.loader import load_kg
from orchestrator.knowledge_growth import (
    CandidateRepository,
    GrowthConfig,
    GrowthService,
    GrowthTopic,
    OpenAIClaimExtractor,
    PromotionPolicy,
    SerperScholarSearch,
    YamlFactPromoter,
)

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LIVE_SCHOLAR") != "1",
    reason="set RUN_LIVE_SCHOLAR=1 to spend live Serper/OpenAI requests",
)


def test_real_scholar_publications_flow_through_a_mutation_free_dry_run(tmp_path):
    serper_key = os.environ["SERPER_API_KEY"]
    openai_key = os.environ["OPENAI_API_KEY"]
    candidates = tmp_path / "candidates"
    report = GrowthService(
        search=SerperScholarSearch(api_key=serper_key),
        extractor=OpenAIClaimExtractor(api_key=openai_key),
        repository=CandidateRepository(candidates),
        promoter=YamlFactPromoter(tmp_path),
        policy=PromotionPolicy(),
        active_knowledge=lambda: load_kg(Path(__file__).resolve().parent.parent),
    ).run(
        [
            GrowthTopic(
                query="honey bee Apis mellifera powered flight peer reviewed",
                domain="biology",
            )
        ],
        GrowthConfig(
            mode="bounded",
            allowed_domains={"biology"},
            max_queries=1,
            max_papers=3,
            max_promotions=1,
            dry_run=True,
        ),
    )

    assert report.queries == 1
    assert report.papers > 0
    assert not candidates.exists()

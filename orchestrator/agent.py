"""Explizite Scholar-Recherche ohne Schreibrechte auf aktives Wissen."""

from __future__ import annotations

import os
from pathlib import Path

from .knowledge_growth import (
    CandidateRepository,
    GrowthConfig,
    GrowthService,
    GrowthTopic,
    create_growth_service,
    SerperScholarSearch,
)


class InvestigativeAgent:
    """Stellt Recherchehinweise zur Prüfung bereit, bestätigt aber keine Fakten."""

    def __init__(
        self,
        trust_threshold: float = 0.75,
        *,
        project_root: Path | None = None,
        growth_service: GrowthService | None = None,
    ) -> None:
        self.trust_threshold = trust_threshold
        self.serper_api_key = os.getenv("SERPER_API_KEY")
        root = project_root or Path(__file__).resolve().parent.parent
        self.repository = CandidateRepository(root / "candidates")
        self.growth_service = growth_service

    def investigate(self, entity_id: str, predicate: str, context_reason: str) -> bool:
        """Recherchiert nur auf Aufruf; False bedeutet keine veröffentlichte Promotion."""
        if not self.serper_api_key:
            print("[Agent] SERPER_API_KEY fehlt; keine Recherche ausgeführt.")
            return False

        query = f'"{entity_id}" "{predicate}"'
        service = self.growth_service
        if service is None and os.getenv("OPENAI_API_KEY"):
            try:
                service = create_growth_service(self.repository.root.parent)
            except Exception as exc:
                print(f"[Agent] GrowthService nicht verfügbar: {type(exc).__name__}")
        if service is not None:
            report = service.run(
                [GrowthTopic(query=query, domain="biology")],
                GrowthConfig(
                    mode="open",
                    max_queries=1,
                    max_papers=5,
                    max_promotions=1,
                ),
            )
            return report.promotions > 0
        try:
            papers = SerperScholarSearch(api_key=self.serper_api_key).search(query, limit=5)
        except Exception as exc:
            print(f"[Agent] Recherche fehlgeschlagen: {type(exc).__name__}")
            return False

        if papers:
            self.repository.stage_unverified(
                "investigative_agent",
                {
                    "entity": entity_id,
                    "predicate": predicate,
                    "reason": context_reason,
                    "query": query,
                    "papers": [paper.model_dump(mode="json") for paper in papers],
                },
            )
            print("[Agent] Recherchehinweise abgelegt; keine Fakten bestätigt oder übernommen.")
        return False

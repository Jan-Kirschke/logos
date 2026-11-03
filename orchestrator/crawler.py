"""Expliziter Scholar-Crawler: Recherche und Vorschläge, keine Direktübernahme."""

from __future__ import annotations

import json
import os
from pathlib import Path

from m3.bootstrapper import OntologyBootstrapper

from .knowledge_growth import (
    GrowthConfig,
    GrowthService,
    GrowthTopic,
    SerperScholarSearch,
    create_growth_service,
)


class ScholarCrawler:
    """Sammelt Recherchehinweise und legt Extraktionen außerhalb des KG ab."""

    def __init__(
        self,
        *,
        project_root: Path | None = None,
        growth_service: GrowthService | None = None,
    ) -> None:
        self.serper_api_key = os.getenv("SERPER_API_KEY")
        self.bootstrapper = OntologyBootstrapper(project_root=project_root)
        self.growth_service = growth_service

    def crawl_and_bootstrap(self, topic: str) -> bool:
        """False bedeutet keine Veröffentlichung, auch bei abgelegten Vorschlägen."""
        service = self.growth_service
        if service is None and os.getenv("OPENAI_API_KEY"):
            try:
                service = create_growth_service(self.bootstrapper.repository.root.parent)
            except Exception as exc:
                print(f"[Crawler] GrowthService nicht verfügbar: {type(exc).__name__}")
        if service is not None:
            report = service.run(
                [GrowthTopic(query=topic, domain="biology")],
                GrowthConfig(
                    mode="open",
                    max_queries=1,
                    max_papers=4,
                    max_promotions=1,
                ),
            )
            return report.promotions > 0
        if not self.serper_api_key:
            print("[Crawler] SERPER_API_KEY fehlt; keine Recherche ausgeführt.")
            return False
        try:
            papers = SerperScholarSearch(api_key=self.serper_api_key).search(topic, limit=4)
        except Exception as exc:
            print(f"[Crawler] Recherche fehlgeschlagen: {type(exc).__name__}")
            return False
        if papers:
            payload = {
                "topic": topic,
                "papers": [paper.model_dump(mode="json") for paper in papers],
            }
            self.bootstrapper.repository.stage_unverified("scholar_crawler", payload)
            self.bootstrapper.bootstrap_from_text(json.dumps(payload, ensure_ascii=False))
            print("[Crawler] Vorschläge abgelegt; keine Fakten oder Ontologie aktiviert.")
        return False

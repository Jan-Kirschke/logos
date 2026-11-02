"""Expliziter Scholar-Crawler: Recherche und Vorschläge, keine Direktübernahme."""

from __future__ import annotations

import json
import os
from pathlib import Path

from m3.bootstrapper import OntologyBootstrapper

from .knowledge_growth import SerperScholarSearch


class ScholarCrawler:
    """Sammelt Recherchehinweise und legt Extraktionen außerhalb des KG ab."""

    def __init__(self, *, project_root: Path | None = None) -> None:
        self.serper_api_key = os.getenv("SERPER_API_KEY")
        self.bootstrapper = OntologyBootstrapper(project_root=project_root)

    def crawl_and_bootstrap(self, topic: str) -> bool:
        """False bedeutet keine Veröffentlichung, auch bei abgelegten Vorschlägen."""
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

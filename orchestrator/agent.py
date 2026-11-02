"""Explizite Scholar-Recherche ohne Schreibrechte auf aktives Wissen."""

from __future__ import annotations

import os
from pathlib import Path

from .knowledge_growth import CandidateRepository, SerperScholarSearch


class InvestigativeAgent:
    """Stellt Recherchehinweise zur Prüfung bereit, bestätigt aber keine Fakten."""

    def __init__(self, trust_threshold: float = 0.75, *, project_root: Path | None = None) -> None:
        self.trust_threshold = trust_threshold
        self.serper_api_key = os.getenv("SERPER_API_KEY")
        root = project_root or Path(__file__).resolve().parent.parent
        self.repository = CandidateRepository(root / "candidates")

    def investigate(self, entity_id: str, predicate: str, context_reason: str) -> bool:
        """Recherchiert nur auf Aufruf; False bedeutet keine veröffentlichte Promotion."""
        if not self.serper_api_key:
            print("[Agent] SERPER_API_KEY fehlt; keine Recherche ausgeführt.")
            return False

        query = f'"{entity_id}" "{predicate}"'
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

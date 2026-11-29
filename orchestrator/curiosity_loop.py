"""Finite graph/candidate-based research selection for the growth loop."""

from __future__ import annotations

import io
import sys
from datetime import UTC, datetime
from pathlib import Path

from m3.loader import load_kg
from .agent import InvestigativeAgent
from .incentives import RewardLedger
from .knowledge_growth import CandidateRepository

COLOR_RESET = "\033[0m"
COLOR_BOLD = "\033[1m"
COLOR_BLUE = "\033[94m"
COLOR_CYAN = "\033[96m"
COLOR_GREEN = "\033[92m"
COLOR_YELLOW = "\033[93m"


def log_header(text: str) -> None:
    print(f"\n{COLOR_BOLD}{COLOR_BLUE}=== {text} ==={COLOR_RESET}")


def log_info(text: str) -> None:
    print(f"  {COLOR_CYAN}ℹ {text}{COLOR_RESET}")


def log_success(text: str) -> None:
    print(f"  {COLOR_GREEN}✔ {text}{COLOR_RESET}")


def log_warning(text: str) -> None:
    print(f"  {COLOR_YELLOW}⚠ {text}{COLOR_RESET}")


def select_research_targets(project_root: Path, *, limit: int = 10) -> list[dict[str, str]]:
    """Select finite, explainable entity/property work not attempted before."""
    kg = load_kg(project_root)
    repository = CandidateRepository(project_root / "candidates")
    reward_tasks = {
        task.key: task.priority for task in RewardLedger(project_root / "incentives").research_tasks()
    }
    attempted = repository.research_attempt_keys()
    targets: list[dict[str, str]] = []
    open_candidates: list[tuple[str, str]] = []
    if repository.root.exists():
        for path in sorted(repository.root.glob("*.yaml")):
            try:
                candidate = repository.get(path.stem)
            except Exception:
                continue
            if candidate.status != "promoted":
                open_candidates.append((candidate.claim.subject, candidate.claim.predicate))

    pairs = list(dict.fromkeys(open_candidates))
    pairs.extend(
        (entity_id, property_id)
        for entity_id in sorted(kg.entities)
        for property_id in sorted(kg.properties)
    )
    pairs.sort(
        key=lambda pair: (
            -reward_tasks.get(f"{pair[0]}\x1f{pair[1]}", 0.0),
            pair[0],
            pair[1],
        )
    )
    for entity_id, property_id in pairs:
        key = f"{entity_id}\x1f{property_id}"
        if key in attempted:
            continue
        targets.append(
            {
                "entity": entity_id,
                "predicate": property_id,
                "query": f'"{entity_id}" "{property_id}"',
                "reason": (
                    "incentive task"
                    if key in reward_tasks
                    else "open candidate"
                    if (entity_id, property_id) in open_candidates
                    else "untried KG pair"
                ),
            }
        )
        if len(targets) >= limit:
            break
    return targets


def run_curiosity_loop(*, project_root: Path | None = None, max_queries: int = 10) -> None:
    if sys.platform == "win32" and hasattr(sys.stdout, "buffer"):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    root = (project_root or Path(__file__).resolve().parent.parent).resolve()
    repository = CandidateRepository(root / "candidates")
    targets = select_research_targets(root, limit=max_queries)
    if not targets:
        log_success("Keine offenen oder bisher nicht versuchten KG-Paare innerhalb des Budgets.")
        return

    log_header("LOGOS -- BEGRENZTE RESEARCH FRONT")
    log_info(f"{len(targets)} endliche Rechercheaufträge ausgewählt; keine Vollständigkeitsbehauptung.")
    agent = InvestigativeAgent(project_root=root)
    for target in targets:
        key = f"{target['entity']}\x1f{target['predicate']}"
        succeeded = agent.investigate(
            target["entity"], target["predicate"], target["reason"]
        )
        repository.record_research_attempt(
            key,
            {
                "entity": target["entity"],
                "predicate": target["predicate"],
                "query": target["query"],
                "result": "promotion" if succeeded else "staged_or_failed",
                "attempted_at": datetime.now(UTC).isoformat(),
            },
        )
        log_info(f"{target['entity']} / {target['predicate']}: Recherche abgeschlossen.")


if __name__ == "__main__":
    run_curiosity_loop()

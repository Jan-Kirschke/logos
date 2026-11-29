"""Explicitly enabled live publication dry-run; never an unattended promotion path."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from .knowledge_growth import GrowthConfig, GrowthTopic, create_growth_service


class LiveDryRunResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: str
    enabled: bool
    reason: str
    report: dict | None = None


def run_live_dry_run(
    project_root: Path,
    *,
    topic: str,
    domain: str,
    enable: bool = False,
    max_queries: int = 10,
    max_papers: int = 20,
) -> LiveDryRunResult:
    if not enable:
        return LiveDryRunResult(
            status="not_run",
            enabled=False,
            reason="Live-Dry-run is opt-in; no network access was attempted.",
        )
    if not os.getenv("SERPER_API_KEY") or not os.getenv("OPENAI_API_KEY"):
        return LiveDryRunResult(
            status="pending_access",
            enabled=True,
            reason="SERPER_API_KEY and OPENAI_API_KEY are required for the live gate.",
        )
    os.environ.setdefault("LOGOS_ENABLE_DOCUMENT_FETCH", "1")
    service = create_growth_service(project_root)
    report = service.run(
        [GrowthTopic(query=topic, domain=domain)],
        GrowthConfig(
            mode="bounded",
            allowed_domains={domain},
            dry_run=True,
            max_queries=max_queries,
            max_papers=max_papers,
            max_promotions=0,
        ),
    )
    gate_errors = list(report.errors)
    if report.documents < 1:
        gate_errors.append("positive gate requires at least one accessible document")
    if report.context_nodes < 1:
        gate_errors.append("positive gate requires non-empty KG context")
    if not report.evidence_mappings:
        gate_errors.append("positive gate requires at least one exact evidence mapping")
    if report.promotions or report.planned_promotions:
        gate_errors.append("live dry-run must not promote")
    report.errors = list(dict.fromkeys(gate_errors))
    has_errors = bool(report.errors)
    return LiveDryRunResult(
        status="blocked" if has_errors else "complete",
        enabled=True,
        reason=(
            "Live dry-run completed with errors; no mutation or promotion occurred."
            if has_errors
            else "Live search, document retrieval, extraction, and KG context ran in dry-run mode."
        ),
        report=report.model_dump(mode="json"),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Opt-in Open-Access-first Live-Dry-run für Publikationsabruf und KG-Kontext; keine Übernahme.",
        epilog=(
            "Open-Access/PMC-Quellen werden bevorzugt. Konfiguration über "
            "LOGOS_OPENAI_MODEL und optional LOGOS_PUBLICATION_HOSTS. "
            "Fehlerstatus blocked bedeutet: "
            "keine Mutation oder Promotion."
        ),
    )
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--topic", required=True)
    parser.add_argument("--domain", required=True)
    parser.add_argument("--enable", action="store_true", help="Netzwerk-Gate ausdrücklich aktivieren")
    parser.add_argument("--max-queries", type=int, default=10)
    parser.add_argument("--max-papers", type=int, default=20)
    args = parser.parse_args(argv)
    result = run_live_dry_run(
        args.project_root,
        topic=args.topic,
        domain=args.domain,
        enable=args.enable,
        max_queries=args.max_queries,
        max_papers=args.max_papers,
    )
    output = result.model_dump_json(indent=2)
    try:
        print(output)
    except UnicodeEncodeError:
        if hasattr(sys.stdout, "buffer"):
            sys.stdout.buffer.write((output + "\n").encode("utf-8"))
        else:
            print(output.encode("ascii", errors="backslashreplace").decode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

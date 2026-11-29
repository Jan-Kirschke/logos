"""Small offline pilot for the knowledge incentive ledger."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from .incentives import ContributionEvent, RewardLedger, RewardPolicy


def run_incentive_pilot(output_path: Path | None = None) -> dict[str, object]:
    output_path = output_path or Path("build") / "incentive_pilot_report.json"
    ledger = RewardLedger(output_path.parent / "incentive-pilot-ledger")
    policy = RewardPolicy()
    event = ContributionEvent(
        contributor_id="anon:researcher-001",
        candidate_id="candidate-pilot-1",
        evidence_ids=["evidence-pilot-1", "evidence-pilot-2"],
        independence_keys=["work-pilot-1", "work-pilot-2"],
        source_version="kg-pilot-before",
        result_version="kg-pilot-after",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    ledger.submit(event)
    settled = policy.evaluate(
        event,
        promoted=True,
        novel=True,
        source_quality=1.0,
        independent=True,
        reused=True,
        stable=True,
    )
    ledger.settle(settled)

    synthetic = ContributionEvent(
        contributor_id="anon:control-001",
        candidate_id="candidate-synthetic-control",
        evidence_ids=["evidence-synthetic"],
        synthetic=True,
    )
    ledger.submit(synthetic)
    held = policy.evaluate(
        synthetic,
        promoted=True,
        novel=True,
        source_quality=1.0,
        independent=True,
        stable=True,
    )
    ledger.settle(held)

    report = {
        "status": "complete",
        "pilot_scope": "offline incentive accounting; not a truth benchmark",
        "settled_rewards": len([item for item in ledger.settlements() if item.status == "settled"]),
        "held_controls": len([item for item in ledger.settlements() if item.status == "held"]),
        "event_count": len(ledger.events()),
        "settlements": [item.model_dump(mode="json") for item in ledger.settlements()],
        "truth_status_changed": False,
        "external_payment": False,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Offline-Pilot für Incentive-Ledger, Anti-Gaming und Settlement."
    )
    parser.add_argument("--output", type=Path, default=Path("build") / "incentive_pilot_report.json")
    args = parser.parse_args()
    print(json.dumps(run_incentive_pilot(args.output), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

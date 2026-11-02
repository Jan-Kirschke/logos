"""LNN overfit-gate at scale (all domains). SLOW -- trains torch.

Env-gated: the default suite skips this (it needs the ``lnn`` extra and
takes a few minutes). Run it explicitly with RUN_LNN=1 after growing the KG
to confirm the classifier still cleanly imitates Clingo:

    RUN_LNN=1 uv run python -m lnn.smoketest_domains

Gate (V1 success criterion, DOCS.md 2.4.7): with ~127 entities the model
must still reach hard-negative & positive accuracy >= 0.90 and final loss
< 0.5. Hard negatives (defaulted-but-blocked, e.g. penguin/emu can_fly,
mercury solid, boa oviparous) are the structurally-hardest class.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

GATE = 0.90
LOSS_CEIL = 0.5


def main() -> int:
    if not os.getenv("RUN_LNN"):
        print("SKIP: lnn.smoketest_domains is gated behind RUN_LNN=1 (trains torch).")
        print("      Run: RUN_LNN=1 uv run python -m lnn.smoketest_domains")
        return 0

    try:
        from .train import TrainConfig, report, train
    except Exception as exc:
        print(f"SKIP: lnn extra not installed ({type(exc).__name__}: {exc}).")
        return 0

    project_root = Path(__file__).resolve().parent.parent
    if not (project_root / "build" / "kg.lance").exists():
        print("Build artifacts missing; run `uv run python -m m3.build` first.")
        return 1

    # Full training run (ignore SMOKETEST epoch shortening for the real gate).
    _model, _ds, samples, outcome = train(project_root, TrainConfig(epochs=200))
    print(report(outcome))

    pos = outcome.accuracy_by_kind.get("positive", 0.0)
    hard = outcome.accuracy_by_kind.get("hard_negative", 0.0)

    failures: list[str] = []
    if pos < GATE:
        failures.append(f"positive accuracy {pos:.3f} < {GATE}")
    if hard < GATE:
        failures.append(f"hard-negative accuracy {hard:.3f} < {GATE}")
    if outcome.final_loss >= LOSS_CEIL:
        failures.append(f"final loss {outcome.final_loss:.3f} >= {LOSS_CEIL}")

    print()
    print("=" * 72)
    print(f"LNN SCALE GATE over {len(samples)} samples ({len(project_root_entities(project_root))} entities)")
    if failures:
        print("FAILED:")
        for f in failures:
            print(f"  - {f}")
        print("Tuning knobs: lnn/samples.py easy_neg_multiplier, walk depth "
              "(lnn/walks.py), or model capacity (lnn/model.py units).")
        return 1
    print(f"PASS: positive={pos:.3f}, hard_negative={hard:.3f}, loss={outcome.final_loss:.3f}")
    print("The classifier still cleanly imitates Clingo after KG growth.")
    return 0


def project_root_entities(project_root: Path):
    from m3.loader import load_kg
    return load_kg(project_root).entities


if __name__ == "__main__":
    sys.exit(main())

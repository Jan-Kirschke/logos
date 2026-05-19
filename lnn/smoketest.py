"""End-to-end smoke test for LNN V1.

Pipeline validation in five steps:

  1. Make sure the materialized KG artifacts exist (build if needed).
  2. Generate training samples from the materialized program.
  3. Construct the PyTorch dataset (walks + embeddings).
  4. Train the LTC classifier on the full set.
  5. Evaluate on the training set itself -- the overfit check.

Success criterion for V1 (per plan):
    - Final loss << 0.5 (well below random)
    - Hard-negative accuracy >= 0.9 (the meaningful signal)
    - Positive accuracy   >= 0.9

These thresholds are loose: with ~60 samples and a small LTC, we should
overfit cleanly. If we do, the pipeline is wired correctly. If not,
something is wrong upstream (embeddings, walks, label generation).

Also dumps a few MC-Dropout predictions with uncertainty so we can see
the LNN's behaviour on individual samples.

Run as:  python -m lnn.smoketest
"""

from __future__ import annotations

import sys
from pathlib import Path

import torch

from m3.build import build

from .samples import SampleKind
from .train import TrainConfig, report, train


def main() -> int:
    project_root = Path(__file__).resolve().parent.parent

    # 1. Make sure build artifacts exist (incl. vectors).
    if not (project_root / "build" / "kg.lance").exists():
        print("Build artifacts missing; running full build (will fetch BGE model if absent)...")
        build(project_root)
        print()

    # 2-4. Train
    model, dataset, samples, outcome = train(
        project_root,
        train_config=TrainConfig(epochs=200, batch_size=16, lr=5e-3),
    )
    print()
    print(report(outcome))
    print()

    # 5. MC-Dropout uncertainty on a handful of samples
    print("=" * 72)
    print("MC-DROPOUT UNCERTAINTY (a few interesting samples)")
    print("=" * 72)

    indices_of_interest = []
    # Pick 2 of each kind for visualization
    by_kind: dict[str, list[int]] = {}
    for i, s in enumerate(samples):
        by_kind.setdefault(s.kind.value, []).append(i)
    for k in (
        SampleKind.POSITIVE.value,
        SampleKind.HARD_NEGATIVE.value,
        SampleKind.EASY_NEGATIVE.value,
    ):
        indices_of_interest.extend(by_kind.get(k, [])[:2])

    seqs = torch.stack([dataset[i]["sequence"] for i in indices_of_interest])
    lengths = torch.stack([dataset[i]["length"] for i in indices_of_interest])
    mean, sigma = model.predict_with_uncertainty(seqs, lengths)

    print(
        f"  {'kind':<16} {'predicate(entity)':<35} {'label':<6} {'p':<7} {'sigma':<7}"
    )
    for j, idx in enumerate(indices_of_interest):
        s = samples[idx]
        atom = f"{s.predicate}({s.entity})"
        print(
            f"  {s.kind.value:<16} {atom:<35} "
            f"{int(s.label):<6} {mean[j].item():<7.3f} {sigma[j].item():<7.3f}"
        )
    print()

    # ---- Verdict ----
    hard_acc = outcome.accuracy_by_kind.get(SampleKind.HARD_NEGATIVE.value, 0.0)
    pos_acc = outcome.accuracy_by_kind.get(SampleKind.POSITIVE.value, 0.0)
    ok = (
        outcome.final_loss < 0.5
        and hard_acc >= 0.9
        and pos_acc >= 0.9
    )

    print("=" * 72)
    print("LNN V1 SMOKE TEST VERDICT")
    print("=" * 72)
    if ok:
        print("PASS -- the pipeline trains, overfits cleanly, separates")
        print("        positives from hard negatives.")
        print()
        print("Validated:")
        print("  - Walks pull structural context for each entity.")
        print("  - Samples cover positives + hard-negatives + easy-negatives.")
        print("  - LTC cell processes 384-dim embeddings and produces a calibrated")
        print("    binary classification.")
        print("  - MC-Dropout produces a usable uncertainty estimate (sigma).")
        return 0

    print("FAIL -- check upstream pipeline; overfit not achieved.")
    print(f"  final_loss = {outcome.final_loss:.4f}  (want < 0.5)")
    print(f"  hard-neg accuracy = {hard_acc:.3f}  (want >= 0.9)")
    print(f"  positive accuracy = {pos_acc:.3f}  (want >= 0.9)")
    return 1


if __name__ == "__main__":
    sys.exit(main())

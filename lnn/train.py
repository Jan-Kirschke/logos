"""Training loop for the LNN consistency classifier.

V1 goal: prove the pipeline trains. Success = the model fits the
training set well enough that it produces correct decisions on
positives + hard negatives.

We are deliberately NOT doing held-out evaluation in V1 because the
dataset is too small (~60 samples) for any held-out result to be
statistically meaningful. The OOD evaluation harness arrives once the
KG is large enough that we can carve out structurally distinct
sub-domains.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import torch
import torch.nn as nn
from torch.utils.data import DataLoader

from .dataset import ConsistencyDataset, DatasetConfig
from .model import LiquidConsistencyClassifier, ModelConfig
from .samples import Sample, SampleKind, generate_samples


@dataclass(frozen=True)
class TrainConfig:
    epochs: int = 200
    batch_size: int = 16
    lr: float = 5e-3
    weight_decay: float = 1e-5
    log_every: int = 20


@dataclass
class TrainOutcome:
    final_loss: float
    final_train_accuracy: float
    accuracy_by_kind: dict[str, float]
    accuracy_by_label: dict[int, float]


def _accuracy_by_kind(
    model: LiquidConsistencyClassifier,
    dataset: ConsistencyDataset,
    samples: list[Sample],
) -> tuple[float, dict[str, float], dict[int, float]]:
    """Per-kind and per-label accuracy on the *training* set itself.
    This is the overfit check, not generalization.
    """
    model.eval()
    loader = DataLoader(dataset, batch_size=64, shuffle=False)
    preds: list[int] = []
    with torch.no_grad():
        for batch in loader:
            logits = model(batch["sequence"], batch["length"])
            preds.extend((torch.sigmoid(logits) > 0.5).long().tolist())

    total = len(samples)
    correct = sum(1 for s, p in zip(samples, preds) if int(s.label) == p)
    overall = correct / total if total else 0.0

    by_kind: dict[str, int] = {}
    total_kind: dict[str, int] = {}
    by_label: dict[int, int] = {}
    total_label: dict[int, int] = {}
    for s, p in zip(samples, preds):
        ok = int(int(s.label) == p)
        by_kind[s.kind.value] = by_kind.get(s.kind.value, 0) + ok
        total_kind[s.kind.value] = total_kind.get(s.kind.value, 0) + 1
        by_label[int(s.label)] = by_label.get(int(s.label), 0) + ok
        total_label[int(s.label)] = total_label.get(int(s.label), 0) + 1

    return (
        overall,
        {k: by_kind[k] / total_kind[k] for k in by_kind},
        {l: by_label[l] / total_label[l] for l in by_label},
    )


def train(
    project_root: Path,
    train_config: TrainConfig = TrainConfig(),
    model_config: ModelConfig = ModelConfig(),
    dataset_config: DatasetConfig = DatasetConfig(),
    seed: int = 42,
) -> tuple[LiquidConsistencyClassifier, ConsistencyDataset, list[Sample], TrainOutcome]:
    torch.manual_seed(seed)

    samples = generate_samples(project_root, rng_seed=seed)
    dataset = ConsistencyDataset(project_root, samples, dataset_config)
    loader = DataLoader(dataset, batch_size=train_config.batch_size, shuffle=True)

    model = LiquidConsistencyClassifier(model_config)
    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=train_config.lr,
        weight_decay=train_config.weight_decay,
    )
    loss_fn = nn.BCEWithLogitsLoss()

    print(
        f"Training on {len(samples)} samples for {train_config.epochs} epochs, "
        f"batch_size={train_config.batch_size}"
    )

    final_loss = 0.0
    for epoch in range(1, train_config.epochs + 1):
        model.train()
        epoch_loss = 0.0
        n_batches = 0
        for batch in loader:
            optimizer.zero_grad()
            logits = model(batch["sequence"], batch["length"])
            loss = loss_fn(logits, batch["label"])
            loss.backward()
            optimizer.step()
            epoch_loss += loss.item()
            n_batches += 1
        avg = epoch_loss / max(1, n_batches)
        final_loss = avg
        if epoch == 1 or epoch % train_config.log_every == 0 or epoch == train_config.epochs:
            print(f"  epoch {epoch:>4d}  loss={avg:.4f}")

    overall, by_kind, by_label = _accuracy_by_kind(model, dataset, samples)

    outcome = TrainOutcome(
        final_loss=final_loss,
        final_train_accuracy=overall,
        accuracy_by_kind=by_kind,
        accuracy_by_label=by_label,
    )
    return model, dataset, samples, outcome


def report(outcome: TrainOutcome) -> str:
    lines = [
        "=" * 72,
        "TRAINING REPORT",
        "=" * 72,
        f"  final loss:         {outcome.final_loss:.4f}",
        f"  train accuracy:     {outcome.final_train_accuracy:.3f}",
        "  accuracy by kind:",
    ]
    for k in (SampleKind.POSITIVE.value, SampleKind.HARD_NEGATIVE.value, SampleKind.EASY_NEGATIVE.value):
        v = outcome.accuracy_by_kind.get(k)
        if v is not None:
            lines.append(f"    {k:<16} {v:.3f}")
    lines.append("  accuracy by label:")
    for l in (0, 1):
        v = outcome.accuracy_by_label.get(l)
        if v is not None:
            lines.append(f"    label={l:<10} {v:.3f}")
    return "\n".join(lines)

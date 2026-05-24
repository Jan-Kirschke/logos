"""LTC binary classifier with MC-Dropout for uncertainty. See DOCS.md 2.4.4."""

from __future__ import annotations

from dataclasses import dataclass

import torch
import torch.nn as nn
from ncps.torch import LTC
from ncps.wirings import AutoNCP


@dataclass(frozen=True)
class ModelConfig:
    input_dim: int = 385       # input embedding dim from FastEmbed + 1 (STS score)
    projected_dim: int = 64    # LTC input size after projection (smaller -> trains faster)
    units: int = 32            # total LTC neurons
    output_size: int = 16      # NCP output neurons (motor neurons in NCP terminology)
    dropout: float = 0.25
    mc_passes: int = 20        # MC-Dropout forward passes for uncertainty


class LiquidConsistencyClassifier(nn.Module):
    """Binary classifier: P(consistent | premise, KG-context)."""

    def __init__(self, config: ModelConfig = ModelConfig()) -> None:
        super().__init__()
        self.config = config

        self.input_proj = nn.Linear(config.input_dim, config.projected_dim)

        wiring = AutoNCP(units=config.units, output_size=config.output_size)
        self.ltc = LTC(
            input_size=config.projected_dim,
            units=wiring,
            batch_first=True,
        )

        self.dropout = nn.Dropout(config.dropout)
        self.head = nn.Linear(config.output_size, 1)

    def forward(
        self,
        sequence: torch.Tensor,  # (B, T, input_dim)
        lengths: torch.Tensor | None = None,  # (B,) -- real lengths, optional
    ) -> torch.Tensor:
        """Returns logits (B,)."""
        x = self.input_proj(sequence)            # (B, T, projected_dim)
        outputs, _ = self.ltc(x)                  # (B, T, output_size)
        if lengths is not None:
            # gather the output at the last real timestep per batch element
            idx = (lengths - 1).clamp(min=0)
            batch_idx = torch.arange(outputs.size(0), device=outputs.device)
            last = outputs[batch_idx, idx]        # (B, output_size)
        else:
            last = outputs[:, -1, :]
        last = self.dropout(last)
        logits = self.head(last).squeeze(-1)      # (B,)
        return logits

    @torch.no_grad()
    def predict_with_uncertainty(
        self,
        sequence: torch.Tensor,
        lengths: torch.Tensor | None = None,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """MC-Dropout inference. Returns (mean_prob, sigma) in [0,1] x R+."""
        # train() keeps dropout active during inference (the MC-Dropout trick).
        self.train()
        try:
            probs = []
            for _ in range(self.config.mc_passes):
                logits = self.forward(sequence, lengths)
                probs.append(torch.sigmoid(logits))
            stacked = torch.stack(probs, dim=0)
            mean = stacked.mean(dim=0)
            sigma = stacked.std(dim=0, unbiased=False)
        finally:
            self.eval()
        return mean, sigma

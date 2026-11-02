"""Siamese Recursive Formula Encoder and Contrastive Loss.

Embeds Logical Intermediate Representation (LIR) trees into a continuous logic space.
"""

from __future__ import annotations

from typing import Any

import torch
import torch.nn as nn

from m3.embed import embed_texts


class SiameseFormulaEncoder(nn.Module):
    """Encodes recursive LIR trees into a 385-dimensional space using operator-specific networks."""

    def __init__(self, dim: int = 385, vocab_size: int = 1000) -> None:
        super().__init__()
        self.dim = dim

        # Learnable embeddings for abstract logic variables (P, Q, R, X, Y etc.)
        self.variable_embeddings = nn.Embedding(vocab_size, dim - 1)
        self.var_map: dict[str, int] = {}

        # Operator networks
        self.not_op = nn.Sequential(
            nn.Linear(dim, dim),
            nn.LayerNorm(dim),
            nn.Tanh()
        )
        self.and_op = nn.Sequential(
            nn.Linear(dim * 2, dim),
            nn.LayerNorm(dim),
            nn.Tanh()
        )
        self.or_op = nn.Sequential(
            nn.Linear(dim * 2, dim),
            nn.LayerNorm(dim),
            nn.Tanh()
        )
        self.implies_op = nn.Sequential(
            nn.Linear(dim * 2, dim),
            nn.LayerNorm(dim),
            nn.Tanh()
        )
        self.equiv_op = nn.Sequential(
            nn.Linear(dim * 2, dim),
            nn.LayerNorm(dim),
            nn.Tanh()
        )

    def _get_variable_id(self, name: str) -> int:
        if name not in self.var_map:
            self.var_map[name] = len(self.var_map) % self.variable_embeddings.num_embeddings
        return self.var_map[name]

    def _get_base_embedding(self, name: str, node_sts: float = 1.0) -> torch.Tensor:
        # Check if the name represents an abstract logical variable (usually single letters)
        if len(name) <= 2:
            var_idx = torch.tensor([self._get_variable_id(name)], device=self.variable_embeddings.weight.device)
            base_emb = self.variable_embeddings(var_idx).squeeze(0)  # (384,)
        else:
            # Fetch FastEmbed representation for semantic names (like "penguin", "can_fly")
            [np_vec] = embed_texts([name])
            base_emb = torch.tensor(np_vec, dtype=torch.float32, device=self.variable_embeddings.weight.device)

        # Concatenate the STS value (making it 385 dimensions)
        sts_tensor = torch.tensor([node_sts], dtype=torch.float32, device=base_emb.device)
        return torch.cat([base_emb, sts_tensor], dim=-1)

    def forward(self, node: Any, node_sts: float = 1.0) -> torch.Tensor:
        """Recursively encode an LIRNode into a 385-dimensional tensor."""
        if node.kind == "atom" or node.kind == "relation":
            return self._get_base_embedding(node.name or "atom", node_sts)

        if node.kind == "not":
            assert node.operands and len(node.operands) == 1
            child_emb = self.forward(node.operands[0], node_sts)
            return self.not_op(child_emb)

        # Multi-operand nodes (and, or, implies, equiv)
        assert node.operands and len(node.operands) >= 1
        child_embs = [self.forward(op, node_sts) for op in node.operands]

        op_map = {
            "and": self.and_op,
            "or": self.or_op,
            "implies": self.implies_op,
            "equiv": self.equiv_op,
        }
        op_fn = op_map.get(node.kind, self.and_op)

        res = child_embs[0]
        for next_emb in child_embs[1:]:
            res = op_fn(torch.cat([res, next_emb], dim=-1))

        return res


class ContrastiveLoss(nn.Module):
    """Contrastive loss for mapping equivalent/non-equivalent logical formulas."""

    def __init__(self, margin: float = 1.0) -> None:
        super().__init__()
        self.margin = margin

    def forward(self, emb_a: torch.Tensor, emb_b: torch.Tensor, label: torch.Tensor) -> torch.Tensor:
        """Calculate loss.

        label: 1 for equivalent pairs, 0 for non-equivalent pairs.
        """
        # Calculate Euclidean distance
        dist = torch.nn.functional.pairwise_distance(emb_a, emb_b, p=2)
        
        # Loss components
        loss_equivalent = label * torch.pow(dist, 2)
        loss_nonequivalent = (1.0 - label) * torch.pow(torch.clamp(self.margin - dist, min=0.0), 2)
        
        return torch.mean(loss_equivalent + loss_nonequivalent)

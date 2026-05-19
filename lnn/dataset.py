"""PyTorch Dataset that turns Samples into (sequence, label) tensors.

Each sample is rendered as a fixed-length sequence of embeddings:

    [ predicate_emb,
      entity_emb,
      walk_step_1_emb,
      walk_step_2_emb,
      ...
      pad_zeros ... ]

The LTC cell consumes the sequence; the final hidden state feeds the
classifier head. Padding is at the tail and a corresponding length is
provided so the loss can mask out the noise contribution.

V1 simplification: we re-use the same FastEmbed model that materialized
the KG (BAAI/bge-small-en-v1.5) to embed predicate descriptions on the
fly. This guarantees the predicate embeddings live in the same space
as the node embeddings.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import Dataset

from m3.build_lance import open_table
from m3.embed import EMBEDDING_DIM, embed_texts
from m3.loader import load_kg

from .samples import Sample
from .walks import WalkConfig, walks_for_entities


@dataclass(frozen=True)
class DatasetConfig:
    max_seq_len: int = 18
    walk_config: WalkConfig = WalkConfig()


def _predicate_descriptions(project_root: Path) -> dict[str, str]:
    """Map predicate names to a short natural-language description we can embed.

    For defeasible rule consequents, use the rule's description (or
    fall back to the consequent name).
    """
    kg = load_kg(project_root)
    out: dict[str, str] = {}
    for r in kg.rules.values():
        desc = r.description or f"{r.consequent_predicate} holds"
        out[r.consequent_predicate] = f"predicate {r.consequent_predicate}: {desc}"
    return out


class ConsistencyDataset(Dataset):
    """Wraps a list of Samples into a Tensor-yielding Dataset."""

    def __init__(
        self,
        project_root: Path,
        samples: list[Sample],
        config: DatasetConfig = DatasetConfig(),
    ) -> None:
        self.samples = samples
        self.config = config
        self.embed_dim = EMBEDDING_DIM

        # Walks for every entity that appears in the samples
        entities = sorted({s.entity for s in samples})
        self._walks: dict[str, list[str]] = walks_for_entities(
            project_root / "build" / "kg.kuzu",
            entities,
            config.walk_config,
        )

        # Embeddings for every node_id we may need (from LanceDB).
        table = open_table(project_root / "build" / "kg.lance")
        needed_ids = set(entities)
        for walk in self._walks.values():
            needed_ids.update(walk)
        # Read all rows via Arrow (no pandas dep) and build a lookup.
        arrow_table = table.to_arrow()
        node_ids = arrow_table["node_id"].to_pylist()
        vectors = arrow_table["vector"].to_pylist()
        self._node_emb: dict[str, np.ndarray] = {}
        for nid, vec in zip(node_ids, vectors):
            if nid in needed_ids:
                self._node_emb[nid] = np.asarray(vec, dtype=np.float32)

        # Predicate embeddings (computed on the fly via FastEmbed)
        preds = sorted({s.predicate for s in samples})
        descs = _predicate_descriptions(project_root)
        pred_texts = [descs.get(p, f"predicate {p}") for p in preds]
        pred_vectors = embed_texts(pred_texts)
        self._pred_emb: dict[str, np.ndarray] = {
            p: np.asarray(v, dtype=np.float32) for p, v in zip(preds, pred_vectors)
        }

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int) -> dict[str, torch.Tensor]:
        s = self.samples[idx]
        seq: list[np.ndarray] = []

        # Token 0: predicate description embedding
        seq.append(self._pred_emb[s.predicate])
        # Token 1: entity embedding
        if s.entity in self._node_emb:
            seq.append(self._node_emb[s.entity])
        else:
            seq.append(np.zeros(self.embed_dim, dtype=np.float32))

        # Tokens 2+: walk-neighbor embeddings (skip entity itself since
        # it's already at position 1)
        for nid in self._walks.get(s.entity, [])[1:]:
            if len(seq) >= self.config.max_seq_len:
                break
            if nid in self._node_emb:
                seq.append(self._node_emb[nid])

        real_len = len(seq)
        # Pad with zeros
        while len(seq) < self.config.max_seq_len:
            seq.append(np.zeros(self.embed_dim, dtype=np.float32))

        sequence = torch.from_numpy(np.stack(seq, axis=0))  # (max_seq_len, dim)
        return {
            "sequence": sequence,
            "length": torch.tensor(real_len, dtype=torch.long),
            "label": torch.tensor(s.label, dtype=torch.float32),
        }

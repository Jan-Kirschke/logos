"""PyTorch Dataset: Samples -> (sequence, length, label) tensors. DOCS.md 2.4.3.

Sequence layout: [predicate_emb, entity_emb, walk_neighbor_embs..., zeros...].
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import Dataset

from m3.build_asp import get_assertion_weight
from m3.reputation import SourceEvaluator
from m3.schema import KnowledgeGraph
from .lir import LIRNode
from .siamese import SiameseFormulaEncoder

from m3.build_lance import open_table
from m3.embed import EMBEDDING_DIM, embed_texts
from m3.loader import load_kg

from .samples import Sample
from .walks import WalkConfig, walks_for_entities


def get_node_sts(node_id: str, kg: KnowledgeGraph) -> float:
    """Calculate the maximum STS of node assertions or default to 1.0."""
    if node_id in kg.entities:
        e = kg.entities[node_id]
        scores = []
        for pa in (*e.hasProperty, *e.lacksProperty):
            scores.append(get_assertion_weight(pa, kg) / 100.0)
        if scores:
            return max(scores)
        return 1.0

    if node_id in kg.rules:
        r = kg.rules[node_id]
        best_sts = 0.0
        evaluator = SourceEvaluator()
        for src in r.sources:
            for possible_id in [src, f"source_{src}"]:
                if possible_id in kg.sources:
                    best_sts = max(best_sts, evaluator.calculate_sts(kg.sources[possible_id]))
        if best_sts > 0.0:
            return best_sts
        return 1.0

    return 1.0


def expand_vector(embedding_384: np.ndarray, sts_value: float) -> np.ndarray:
    """Concatenate 384-dimensional embedding with 1-dimensional STS score."""
    return np.concatenate([embedding_384, [sts_value]], axis=0).astype(np.float32)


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
        self.project_root = project_root
        self._kg = load_kg(project_root)
        self.samples = samples
        self.config = config
        self.embed_dim = EMBEDDING_DIM

        # Initialize and load Siamese formula encoder
        self.siamese_encoder = SiameseFormulaEncoder()
        siamese_path = project_root / "build" / "siamese.pt"
        if siamese_path.exists():
            try:
                self.siamese_encoder.load_state_dict(torch.load(siamese_path, weights_only=True))
                print(f"[Dataset] Loaded Siamese Formula Encoder weights from {siamese_path}")
            except Exception as e:
                print(f"[Dataset] Warning: Failed to load Siamese weights: {e}")

        # Predicate embeddings (computed on the fly via FastEmbed)
        preds = sorted({s.predicate for s in samples})
        descs = _predicate_descriptions(project_root)
        pred_texts = [descs.get(p, f"predicate {p}") for p in preds]
        pred_vectors = embed_texts(pred_texts)
        self._pred_emb: dict[str, np.ndarray] = {
            p: np.asarray(v, dtype=np.float32) for p, v in zip(preds, pred_vectors)
        }

        # Precompute and cache Siamese claim embeddings for all samples
        self._claim_embeddings: list[np.ndarray] = []
        for s in samples:
            claim_node = LIRNode.atom(s.predicate, [s.entity])
            pred_sts = get_node_sts(s.predicate, self._kg)
            with torch.no_grad():
                claim_tensor = self.siamese_encoder(claim_node, pred_sts)
                claim_vec = claim_tensor.cpu().numpy().astype(np.float32)
            self._claim_embeddings.append(claim_vec)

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

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int) -> dict[str, torch.Tensor]:
        s = self.samples[idx]
        kg = self._kg

        # Retrieve precomputed logical claim vector from cache
        claim_vec = self._claim_embeddings[idx]
        seq: list[np.ndarray] = [claim_vec]

        if s.entity in self._node_emb:
            ent_sts = get_node_sts(s.entity, kg)
            ent_vec = expand_vector(self._node_emb[s.entity], ent_sts)
            seq.append(ent_vec)
        else:
            seq.append(np.zeros(self.embed_dim + 1, dtype=np.float32))

        # Walk[0] is the entity itself, already added above.
        for nid in self._walks.get(s.entity, [])[1:]:
            if len(seq) >= self.config.max_seq_len:
                break
            if nid in self._node_emb:
                n_sts = get_node_sts(nid, kg)
                n_vec = expand_vector(self._node_emb[nid], n_sts)
                seq.append(n_vec)

        real_len = len(seq)
        while len(seq) < self.config.max_seq_len:
            seq.append(np.zeros(self.embed_dim + 1, dtype=np.float32))

        sequence = torch.from_numpy(np.stack(seq, axis=0))  # (max_seq_len, dim)
        return {
            "sequence": sequence,
            "length": torch.tensor(real_len, dtype=torch.long),
            "label": torch.tensor(s.label, dtype=torch.float32),
        }

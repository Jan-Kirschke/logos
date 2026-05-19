"""On-demand LNN inference for a single (entity, predicate) pair.

The training loop builds a Dataset that materializes sequences for each
Sample. For orchestrator use we want the same sequence-building logic
but on demand, without going through a Sample/DataLoader.

This module exposes:
  - `build_sequence_for(entity_id, predicate_name, ...)` -> tensor
  - `predict(model, entity_id, predicate_name, ...)`     -> (p, sigma)

It reuses the same KuzuDB walks + LanceDB embeddings + FastEmbed
predicate description as the training Dataset, so the model sees
inference inputs that look just like training inputs.
"""

from __future__ import annotations

import functools
from pathlib import Path

import numpy as np
import torch

from m3.build_lance import open_table
from m3.embed import EMBEDDING_DIM, embed_texts
from m3.loader import load_kg

from .dataset import DatasetConfig
from .model import LiquidConsistencyClassifier
from .walks import walk_for_entity
import kuzu


@functools.lru_cache(maxsize=1)
def _kg_data(project_root: Path):
    kg = load_kg(project_root)
    return kg


@functools.lru_cache(maxsize=1)
def _kuzu_conn(project_root: Path) -> kuzu.Connection:
    db = kuzu.Database(str(project_root / "build" / "kg.kuzu"), read_only=True)
    return kuzu.Connection(db)


@functools.lru_cache(maxsize=1)
def _node_embeddings(project_root: Path) -> dict[str, np.ndarray]:
    table = open_table(project_root / "build" / "kg.lance")
    arrow = table.to_arrow()
    ids = arrow["node_id"].to_pylist()
    vecs = arrow["vector"].to_pylist()
    return {nid: np.asarray(v, dtype=np.float32) for nid, v in zip(ids, vecs)}


@functools.lru_cache(maxsize=64)
def _embed_predicate(project_root: Path, predicate_name: str) -> np.ndarray:
    kg = _kg_data(project_root)
    description = None
    for r in kg.rules.values():
        if r.consequent_predicate == predicate_name:
            description = r.description or predicate_name
            break
    text = (
        f"predicate {predicate_name}: {description}"
        if description
        else f"predicate {predicate_name}"
    )
    [vec] = embed_texts([text])
    return np.asarray(vec, dtype=np.float32)


def build_sequence_for(
    project_root: Path,
    entity_id: str,
    predicate_name: str,
    config: DatasetConfig = DatasetConfig(),
) -> tuple[torch.Tensor, int]:
    """Build the (sequence, length) inputs for the LNN model.

    Returns:
        sequence: (1, max_seq_len, EMBEDDING_DIM) -- batch of 1
        length:   the real (non-padded) length, as a Python int
    """
    pred_emb = _embed_predicate(project_root, predicate_name)
    node_emb = _node_embeddings(project_root)
    conn = _kuzu_conn(project_root)

    seq: list[np.ndarray] = [pred_emb]

    if entity_id in node_emb:
        seq.append(node_emb[entity_id])
    else:
        seq.append(np.zeros(EMBEDDING_DIM, dtype=np.float32))

    walk = walk_for_entity(conn, entity_id, config.walk_config)
    for nid in walk[1:]:                       # skip entity itself
        if len(seq) >= config.max_seq_len:
            break
        if nid in node_emb:
            seq.append(node_emb[nid])

    real_len = len(seq)
    while len(seq) < config.max_seq_len:
        seq.append(np.zeros(EMBEDDING_DIM, dtype=np.float32))

    tensor = torch.from_numpy(np.stack(seq, axis=0)).unsqueeze(0)  # (1, T, D)
    return tensor, real_len


def predict(
    project_root: Path,
    model: LiquidConsistencyClassifier,
    entity_id: str,
    predicate_name: str,
    config: DatasetConfig = DatasetConfig(),
) -> tuple[float, float]:
    """Return (P(consistent), sigma) from MC-Dropout."""
    sequence, length = build_sequence_for(project_root, entity_id, predicate_name, config)
    lengths = torch.tensor([length], dtype=torch.long)
    mean, sigma = model.predict_with_uncertainty(sequence, lengths)
    return float(mean[0].item()), float(sigma[0].item())

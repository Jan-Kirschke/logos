"""Single-pair LNN inference for the orchestrator. See DOCS.md 2.4.6."""

from __future__ import annotations

import functools
from pathlib import Path

import kuzu
import numpy as np
import torch

from m3.build_lance import open_table
from m3.embed import EMBEDDING_DIM, embed_texts
from m3.loader import load_kg
from m3.runtime import published_version

from .dataset import DatasetConfig, expand_vector, get_node_sts
from .lir import LIRNode
from .siamese import SiameseFormulaEncoder
from .model import LiquidConsistencyClassifier
from .walks import walk_for_entity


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
        sequence: (1, max_seq_len, 385) -- batch of 1
        length:   the real (non-padded) length, as a Python int
    """
    published_version(project_root)
    kg = load_kg(project_root)

    # Load Siamese Formula Encoder
    siamese_encoder = SiameseFormulaEncoder()
    siamese_path = project_root / "build" / "siamese.pt"
    if siamese_path.exists():
        try:
            siamese_encoder.load_state_dict(torch.load(siamese_path, weights_only=True))
        except Exception as e:
            print(f"[Inference] Warning: Failed to load Siamese weights: {e}")

    claim_node = LIRNode.atom(predicate_name, [entity_id])
    pred_sts = get_node_sts(predicate_name, kg)
    with torch.no_grad():
        claim_tensor = siamese_encoder(claim_node, pred_sts)
        claim_vec = claim_tensor.cpu().numpy().astype(np.float32)

    node_emb = _node_embeddings(project_root)
    conn = _kuzu_conn(project_root)

    seq: list[np.ndarray] = [claim_vec]

    if entity_id in node_emb:
        ent_sts = get_node_sts(entity_id, kg)
        ent_vec = expand_vector(node_emb[entity_id], ent_sts)
        seq.append(ent_vec)
    else:
        seq.append(np.zeros(EMBEDDING_DIM + 1, dtype=np.float32))

    walk = walk_for_entity(conn, entity_id, config.walk_config)
    for nid in walk[1:]:                       # skip entity itself
        if len(seq) >= config.max_seq_len:
            break
        if nid in node_emb:
            n_sts = get_node_sts(nid, kg)
            n_vec = expand_vector(node_emb[nid], n_sts)
            seq.append(n_vec)

    real_len = len(seq)
    while len(seq) < config.max_seq_len:
        seq.append(np.zeros(EMBEDDING_DIM + 1, dtype=np.float32))

    tensor = torch.from_numpy(np.stack(seq, axis=0)).unsqueeze(0)  # (1, T, 385)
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

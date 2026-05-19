"""Grounding: surface term -> KG node id.

Two-stage policy (per plan section 5):

  1. Exact lexicon match -- if the surface text matches a known KG
     label or alias (case-folded), return that node directly with
     confidence 1.0. Cheap, deterministic, no embeddings needed.

  2. Embedding similarity via LanceDB. The top hit must beat both
     `min_confidence` and the runner-up by `margin` to be considered
     unambiguous. Otherwise we return the top candidates and let the
     caller decide.

The grounder is intentionally context-free in V1 -- it takes only a
surface term. A later iteration will pass surrounding-sentence context
to disambiguate cases like "Vogel" (bird / surname).
"""

from __future__ import annotations

import functools
from dataclasses import dataclass
from pathlib import Path

from m3.build_lance import open_table
from m3.embed import embed_texts
from m3.loader import load_kg
from m3.schema import KnowledgeGraph

from .ir import GroundedTerm, GroundingCandidate


# Node types we will accept for the consequent of a universal premise.
PREDICATE_TYPES = ("property", "defeasible_rule", "concept")


@dataclass(frozen=True)
class GrounderConfig:
    """Knobs for the grounding policy."""
    top_k: int = 5
    min_confidence: float = 0.5      # lower bound on similarity (1 - distance/2)
    margin: float = 0.03             # top-1 must beat top-2 by this much
    node_type_filter: str | None = None  # 'concept' | 'entity' | 'property' | 'defeasible_rule' | None


def _try_singular(surface: str) -> str | None:
    """Cheap depluralization for English plurals so 'birds' -> 'bird'.
    Returns None when no transformation applies."""
    low = surface.strip().lower()
    if not low:
        return None
    if low.endswith("ies") and len(low) > 3:
        return surface[:-3] + "y"
    if low.endswith(("ches", "shes", "xes")):
        return surface[:-2]
    if low.endswith("s") and not low.endswith("ss"):
        return surface[:-1]
    return None


class Grounder:
    """Grounding entry point. Holds the KG + LanceDB connection."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root
        self._kg: KnowledgeGraph = load_kg(project_root)
        self._lance = open_table(project_root / "build" / "kg.lance")

        # Build a fast case-insensitive lexicon: surface -> (node_id, node_type, confidence)
        self._lexicon: dict[str, tuple[str, str]] = {}
        for cid, c in self._kg.concepts.items():
            self._lexicon[cid.lower()] = (cid, "concept")
            self._lexicon[c.label.lower()] = (cid, "concept")
        for pid, p in self._kg.properties.items():
            self._lexicon[pid.lower()] = (pid, "property")
            self._lexicon[p.label.lower()] = (pid, "property")
        for eid, e in self._kg.entities.items():
            self._lexicon[eid.lower()] = (eid, "entity")
            for lab in e.labels:
                self._lexicon[lab.lower()] = (eid, "entity")
        for rid, r in self._kg.rules.items():
            self._lexicon[rid.lower()] = (rid, "defeasible_rule")
            # Also map the consequent predicate name (with underscore and space)
            cp = r.consequent_predicate
            self._lexicon[cp.lower()] = (rid, "defeasible_rule")
            self._lexicon[cp.replace("_", " ").lower()] = (rid, "defeasible_rule")

    def ground(
        self,
        surface: str,
        config: GrounderConfig = GrounderConfig(),
    ) -> GroundedTerm:
        s = surface.strip()
        s_lower = s.lower()

        # 1. Exact lexicon match (try original, then singularized)
        for candidate in (s_lower, _try_singular(s_lower)):
            if candidate is None:
                continue
            if candidate not in self._lexicon:
                continue
            node_id, node_type = self._lexicon[candidate]
            if config.node_type_filter and node_type != config.node_type_filter:
                continue
            return GroundedTerm(
                surface=surface,
                symbol_id=node_id,
                node_type=node_type,  # type: ignore[arg-type]
                confidence=1.0,
                candidates=[],
            )

        # 2. Embedding search
        [vec] = embed_texts([s])
        q = self._lance.search(vec).limit(config.top_k).select(["node_id", "node_type", "text"])
        if config.node_type_filter:
            q = q.where(f"node_type = '{config.node_type_filter}'")
        hits = q.to_list()

        candidates: list[GroundingCandidate] = []
        for h in hits:
            candidates.append(
                GroundingCandidate(
                    node_id=h["node_id"],
                    node_type=h["node_type"],
                    text=h["text"],
                    distance=float(h.get("_distance", 0.0)),
                )
            )

        if not candidates:
            return GroundedTerm(
                surface=surface,
                symbol_id=None,
                node_type=None,
                confidence=0.0,
                candidates=[],
            )

        # Convert L2 distance to a coarse similarity in [0, 1].
        # BGE-small embeddings are L2-normalized so distances are in [0, 2].
        top = candidates[0]
        runner_up_dist = candidates[1].distance if len(candidates) > 1 else 2.0
        sim = max(0.0, 1.0 - top.distance / 2.0)
        margin_ok = (runner_up_dist - top.distance) / 2.0 >= config.margin

        if sim >= config.min_confidence and margin_ok:
            return GroundedTerm(
                surface=surface,
                symbol_id=top.node_id,
                node_type=top.node_type,  # type: ignore[arg-type]
                confidence=sim,
                candidates=candidates[1:],
            )
        return GroundedTerm(
            surface=surface,
            symbol_id=None,
            node_type=None,
            confidence=sim,
            candidates=candidates,
        )


@functools.lru_cache(maxsize=1)
def default_grounder() -> Grounder:
    project_root = Path(__file__).resolve().parent.parent
    return Grounder(project_root)

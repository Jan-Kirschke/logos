"""Surface term -> KG node id using lexical, vector, and optional KG context."""

from __future__ import annotations

import functools
import os
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Silence LanceDB Rust warnings
os.environ["RUST_LOG"] = "error"

from m3.build_lance import open_table
from m3.embed import embed_texts
from m3.loader import load_kg
from m3.runtime import published_version
from m3.schema import KnowledgeGraph, normalize_alias

from .ir import GraphEvidence, GroundedTerm, GroundingCandidate

# Node types accepted for the consequent of a universal premise.
PREDICATE_TYPES = ("property", "defeasible_rule", "concept")


@dataclass(frozen=True)
class GrounderConfig:
    """Knobs for the grounding policy."""

    top_k: int = 5
    min_confidence: float = 0.5      # lower bound on similarity (1 - distance/2)
    margin: float = 0.03             # top-1 must beat top-2 by this much
    node_type_filter: str | None = None  # concept | entity | property | defeasible_rule


@dataclass(frozen=True)
class _ContextNode:
    node_id: str
    node_type: str


_DEFAULT_GROUNDER_CONFIG = GrounderConfig()


GroundingContextItem = GroundedTerm | GroundingCandidate | str | dict[str, Any]
GroundingContext = Sequence[GroundingContextItem]


def _try_singular(surface: str) -> str | None:
    """Cheap depluralization for English plurals so ``birds`` -> ``bird``."""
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
        self.project_root = project_root.resolve()
        published_version(self.project_root)
        self._kg: KnowledgeGraph = load_kg(self.project_root)
        self._lance = open_table(project_root / "build" / "kg.lance")

        # Keep every lexical hit. A dict[str, tuple] silently discarded
        # same-label nodes and made safe disambiguation impossible.
        self._lexicon: dict[str, list[tuple[str, str]]] = {}
        self._lexicon_text: dict[tuple[str, str], str] = {}
        for cid, c in self._kg.concepts.items():
            self._add_lexicon(cid, cid, "concept")
            self._add_lexicon(c.label, cid, "concept")
            for alias in c.aliases:
                self._add_lexicon(alias, cid, "concept")
        for pid, p in self._kg.properties.items():
            self._add_lexicon(pid, pid, "property")
            self._add_lexicon(p.label, pid, "property")
        for eid, e in self._kg.entities.items():
            self._add_lexicon(eid, eid, "entity")
            for label in e.labels:
                self._add_lexicon(label, eid, "entity")
        for rid, r in self._kg.rules.items():
            self._add_lexicon(rid, rid, "defeasible_rule")
            self._add_lexicon(r.consequent_predicate, rid, "defeasible_rule")
            self._add_lexicon(
                r.consequent_predicate.replace("_", " "), rid, "defeasible_rule"
            )

    def _add_lexicon(self, text: str, node_id: str, node_type: str) -> None:
        key = normalize_alias(text)
        if not key:
            return
        hit = (node_id, node_type)
        entries = self._lexicon.setdefault(key, [])
        if hit not in entries:
            entries.append(hit)
        self._lexicon_text.setdefault(hit, text.strip())

    def _lexicon_hits(self, key: str) -> list[tuple[str, str]]:
        """Read both the current list representation and old test fixtures."""
        value = self._lexicon.get(key, [])
        if isinstance(value, tuple):
            return [value]
        return list(value)

    def _node_text(self, node_id: str, node_type: str, fallback: str) -> str:
        return self._lexicon_text.get((node_id, node_type), fallback)

    def _exact_candidates(
        self,
        surface: str,
        config: GrounderConfig,
    ) -> list[GroundingCandidate]:
        candidates: list[GroundingCandidate] = []
        seen: set[tuple[str, str]] = set()
        surface_normalized = normalize_alias(surface)
        for key in (surface_normalized, _try_singular(surface_normalized)):
            if key is None:
                continue
            for node_id, node_type in self._lexicon_hits(key):
                if config.node_type_filter and node_type != config.node_type_filter:
                    continue
                identity = (node_id, node_type)
                if identity in seen:
                    continue
                seen.add(identity)
                candidates.append(
                    GroundingCandidate(
                        node_id=node_id,
                        node_type=node_type,  # type: ignore[arg-type]
                        text=self._node_text(node_id, node_type, surface),
                        distance=0.0,
                    )
                )
        return candidates

    def _vector_candidates(
        self,
        surface: str,
        config: GrounderConfig,
    ) -> list[GroundingCandidate]:
        if config.top_k <= 0:
            return []
        [vec] = embed_texts([surface])
        query = self._lance.search(vec)
        if config.node_type_filter:
            query = query.where(f"node_type = '{config.node_type_filter}'")
        hits = query.limit(config.top_k).select(
            ["node_id", "node_type", "text"]
        ).to_list()

        candidates: list[GroundingCandidate] = []
        seen: set[tuple[str, str]] = set()
        for hit in hits:
            node_id = str(hit["node_id"])
            node_type = str(hit["node_type"])
            identity = (node_id, node_type)
            if identity in seen:
                continue
            seen.add(identity)
            candidates.append(
                GroundingCandidate(
                    node_id=node_id,
                    node_type=node_type,  # type: ignore[arg-type]
                    text=str(hit["text"]),
                    distance=float(hit.get("_distance", hit.get("distance", 0.0))),
                )
            )
        return candidates

    def _context_items(
        self,
        context: GroundingContextItem | Iterable[GroundingContextItem] | None,
        grounding_context: GroundingContextItem | Iterable[GroundingContextItem] | None,
        graph_context: GroundingContextItem | Iterable[GroundingContextItem] | None,
    ) -> list[GroundingContextItem]:
        values = [value for value in (context, grounding_context, graph_context) if value is not None]
        items: list[GroundingContextItem] = []
        for value in values:
            if isinstance(value, (GroundedTerm, GroundingCandidate, str, dict)):
                items.append(value)
            else:
                items.extend(value)
        return items

    def _node_types_for_id(self, node_id: str) -> list[str]:
        types: list[str] = []
        for node_type, nodes in (
            ("concept", self._kg.concepts),
            ("property", self._kg.properties),
            ("entity", self._kg.entities),
            ("defeasible_rule", self._kg.rules),
        ):
            if node_id in nodes:
                types.append(node_type)
        return types

    def _resolve_context_item(self, item: GroundingContextItem) -> list[_ContextNode]:
        if isinstance(item, GroundedTerm):
            if item.symbol_id is None:
                return []
            if item.node_type is not None:
                return [_ContextNode(item.symbol_id, item.node_type)]
            return [
                _ContextNode(item.symbol_id, node_type)
                for node_type in self._node_types_for_id(item.symbol_id)
            ]
        if isinstance(item, GroundingCandidate):
            return [_ContextNode(item.node_id, item.node_type)]
        if isinstance(item, dict):
            node_id = item.get("symbol_id", item.get("node_id", item.get("id")))
            if not isinstance(node_id, str):
                return []
            node_type = item.get("node_type")
            if isinstance(node_type, str):
                return [_ContextNode(node_id, node_type)]
            return [
                _ContextNode(node_id, candidate_type)
                for candidate_type in self._node_types_for_id(node_id)
            ]

        node_id = item
        node_types = self._node_types_for_id(node_id)
        if node_types:
            return [_ContextNode(node_id, node_type) for node_type in node_types]
        return [
            _ContextNode(candidate_id, candidate_type)
            for candidate_id, candidate_type in self._lexicon_hits(normalize_alias(node_id))
        ]

    def _context_nodes(
        self,
        context: GroundingContextItem | Iterable[GroundingContextItem] | None,
        grounding_context: GroundingContextItem | Iterable[GroundingContextItem] | None = None,
        graph_context: GroundingContextItem | Iterable[GroundingContextItem] | None = None,
    ) -> list[_ContextNode]:
        items = self._context_items(context, grounding_context, graph_context)
        nodes: list[_ContextNode] = []
        seen: set[tuple[str, str]] = set()
        for item in items:
            for node in self._resolve_context_item(item):
                identity = (node.node_id, node.node_type)
                if identity not in seen:
                    seen.add(identity)
                    nodes.append(node)
        return nodes

    def _edge(self, relation_type: str, source_id: str, target_id: str) -> GraphEvidence:
        return GraphEvidence(
            relation_type=relation_type,
            source_id=source_id,
            target_id=target_id,
        )

    def _taxonomy_path(self, child_id: str, ancestor_id: str) -> list[GraphEvidence] | None:
        """Return the directed child -> parent path, if one exists."""
        if child_id not in self._kg.concepts or ancestor_id not in self._kg.concepts:
            return None
        if child_id == ancestor_id:
            return []

        stack: list[tuple[str, list[GraphEvidence]]] = [(child_id, [])]
        visited: set[str] = set()
        while stack:
            current, path = stack.pop()
            if current in visited:
                continue
            visited.add(current)
            concept = self._kg.concepts.get(current)
            if concept is None:
                continue
            for parent_id in concept.subClassOf:
                next_path = path + [self._edge("SubClassOf", current, parent_id)]
                if parent_id == ancestor_id:
                    return next_path
                stack.append((parent_id, next_path))
        return None

    def _entity_to_concept_path(
        self,
        entity_id: str,
        concept_id: str,
    ) -> list[GraphEvidence] | None:
        entity = self._kg.entities.get(entity_id)
        if entity is None:
            return None
        for type_id in entity.all_types:
            instance_path = [self._edge("InstanceOf", entity_id, type_id)]
            if type_id == concept_id:
                return instance_path
            taxonomy_path = self._taxonomy_path(type_id, concept_id)
            if taxonomy_path is not None:
                return instance_path + taxonomy_path
        return None

    def _context_to_concept_path(
        self,
        context: _ContextNode,
        concept_id: str,
    ) -> list[GraphEvidence] | None:
        if context.node_type == "entity":
            return self._entity_to_concept_path(context.node_id, concept_id)
        if context.node_type == "concept":
            return self._taxonomy_path(context.node_id, concept_id)
        return None

    def _candidate_evidence(
        self,
        context: _ContextNode,
        candidate: GroundingCandidate,
    ) -> list[GraphEvidence]:
        """Evaluate only the explicitly supported, directed KG patterns."""
        if candidate.node_type == "concept":
            if context.node_type == "entity":
                path = self._entity_to_concept_path(context.node_id, candidate.node_id)
                return path or []
            if context.node_type == "concept":
                path = self._taxonomy_path(context.node_id, candidate.node_id)
                return path or []
            if context.node_type == "defeasible_rule":
                rule = self._kg.rules.get(context.node_id)
                if rule is None:
                    return []
                path = self._taxonomy_path(rule.antecedent_concept, candidate.node_id)
                if path is None:
                    return []
                return [
                    self._edge("AntecedentOf", rule.antecedent_concept, rule.id),
                    *path,
                ]
            return []

        if candidate.node_type == "entity":
            if context.node_type != "concept":
                return []
            # The stored direction remains Entity -> InstanceOf -> Concept;
            # the context selects entities whose type is below that concept.
            return self._entity_to_concept_path(candidate.node_id, context.node_id) or []

        if candidate.node_type == "defeasible_rule":
            rule = self._kg.rules.get(candidate.node_id)
            if rule is None:
                return []
            path = self._context_to_concept_path(context, rule.antecedent_concept)
            if path is None:
                return []
            return [
                *path,
                self._edge("AntecedentOf", rule.antecedent_concept, rule.id),
                # Consequent is a typed field in the source KG rather than a
                # materialized node; retain it as evidence without using a
                # property assertion.
                self._edge("Consequent", rule.id, rule.consequent_predicate),
            ]

        # In particular, do not use HasProperty/LacksProperty here. The
        # property being queried must not decide its own grounding.
        return []

    def graph_compatibility(
        self,
        context: GroundingContextItem | Iterable[GroundingContextItem] | None,
        candidate: GroundingCandidate,
    ) -> list[GraphEvidence]:
        """Return typed positive evidence for a candidate, if any."""
        evidence: list[GraphEvidence] = []
        seen: set[tuple[str, str, str]] = set()
        for context_node in self._context_nodes(context):
            for record in self._candidate_evidence(context_node, candidate):
                key = (record.relation_type, record.source_id, record.target_id)
                if key not in seen:
                    seen.add(key)
                    evidence.append(record)
        return evidence

    # Private spelling kept close to the implementation for callers/tests that
    # want to inspect the compatibility decision without depending on storage.
    _graph_compatibility = graph_compatibility

    @staticmethod
    def _similarity(distance: float) -> float:
        # BGE-small embeddings are L2-normalized, so distances are normally
        # in [0, 2]. Clamp malformed/future index values to the contract.
        return max(0.0, min(1.0, 1.0 - distance / 2.0))

    @staticmethod
    def _same_candidate(left: GroundingCandidate, right: GroundingCandidate) -> bool:
        return left.node_id == right.node_id and left.node_type == right.node_type

    def _ungrounded(
        self,
        surface: str,
        candidates: list[GroundingCandidate],
        confidence: float,
        graph_evidence: list[GraphEvidence] | None = None,
    ) -> GroundedTerm:
        return GroundedTerm(
            surface=surface,
            symbol_id=None,
            node_type=None,
            confidence=confidence,
            candidates=candidates,
            graph_evidence=graph_evidence or [],
        )

    def _select_without_context(
        self,
        surface: str,
        candidates: list[GroundingCandidate],
        config: GrounderConfig,
    ) -> GroundedTerm:
        if not candidates:
            return self._ungrounded(surface, [], 0.0)
        top = candidates[0]
        top_similarity = self._similarity(top.distance)
        runner_distance = candidates[1].distance if len(candidates) > 1 else 2.0
        margin_ok = (runner_distance - top.distance) / 2.0 >= config.margin
        if top_similarity >= config.min_confidence and margin_ok:
            return GroundedTerm(
                surface=surface,
                symbol_id=top.node_id,
                node_type=top.node_type,  # type: ignore[arg-type]
                confidence=top_similarity,
                candidates=candidates[1:],
            )
        return self._ungrounded(surface, candidates, top_similarity)

    def _select_with_context(
        self,
        surface: str,
        candidates: list[GroundingCandidate],
        config: GrounderConfig,
        context: GroundingContextItem | Iterable[GroundingContextItem],
    ) -> GroundedTerm:
        scored = [
            (candidate, self._similarity(candidate.distance), self.graph_compatibility(context, candidate))
            for candidate in candidates
        ]
        eligible = [entry for entry in scored if entry[1] >= config.min_confidence]
        supported = [entry for entry in eligible if entry[2]]
        if not supported:
            evidence = [record for _, _, records in scored for record in records]
            return self._ungrounded(
                surface,
                candidates,
                max((similarity for _, similarity, _ in scored), default=0.0),
                evidence,
            )

        # Graph support is the primary rank. Similarity is only used among
        # candidates with positive typed evidence.
        supported.sort(key=lambda entry: entry[0].distance)
        winner, winner_similarity, winner_evidence = supported[0]
        runner_distance = supported[1][0].distance if len(supported) > 1 else 2.0
        margin_ok = (runner_distance - winner.distance) / 2.0 >= config.margin
        if not margin_ok:
            evidence = [record for _, _, records in supported for record in records]
            return self._ungrounded(
                surface,
                candidates,
                max((similarity for _, similarity, _ in scored), default=0.0),
                evidence,
            )

        return GroundedTerm(
            surface=surface,
            symbol_id=winner.node_id,
            node_type=winner.node_type,  # type: ignore[arg-type]
            confidence=winner_similarity,
            candidates=[
                candidate
                for candidate in candidates
                if not self._same_candidate(candidate, winner)
            ],
            graph_evidence=winner_evidence,
        )

    def ground(
        self,
        surface: str,
        config: GrounderConfig = _DEFAULT_GROUNDER_CONFIG,
        context: GroundingContextItem | Iterable[GroundingContextItem] | None = None,
        *,
        grounding_context: GroundingContextItem | Iterable[GroundingContextItem] | None = None,
        graph_context: GroundingContextItem | Iterable[GroundingContextItem] | None = None,
        context_workspace: object | None = None,
    ) -> GroundedTerm:
        """Ground ``surface`` with optional same-statement graph context.

        A unique exact lexical hit remains the fast path. Multiple exact hits
        and vector candidates require a positive, directed KG path when
        context is supplied; absent or tied evidence stays ungrounded.
        """
        # Permit ``ground(surface, context)`` while retaining the historical
        # second positional GrounderConfig API.
        if not isinstance(config, GrounderConfig):
            if context is not None:
                raise TypeError("config must be GrounderConfig when context is supplied")
            context = config  # type: ignore[assignment]
            config = GrounderConfig()

        s = surface.strip()
        context_items = self._context_items(context, grounding_context, graph_context)
        if context_workspace is not None:
            context_items.extend(getattr(context_workspace, "entity_ids", ()))
        has_context = bool(self._context_nodes(context_items))

        exact = self._exact_candidates(s, config)
        if len(exact) == 1:
            return GroundedTerm(
                surface=surface,
                symbol_id=exact[0].node_id,
                node_type=exact[0].node_type,  # type: ignore[arg-type]
                confidence=1.0,
                candidates=[],
            )
        if exact:
            if not has_context:
                return self._ungrounded(surface, exact, 1.0)
            return self._select_with_context(surface, exact, config, context_items)

        candidates = self._vector_candidates(s, config)
        if not candidates:
            return self._ungrounded(surface, [], 0.0)
        if not has_context:
            return self._select_without_context(surface, candidates, config)
        return self._select_with_context(surface, candidates, config, context_items)


@functools.lru_cache(maxsize=2)
def _default_grounder(version: str | None) -> Grounder:
    project_root = Path(__file__).resolve().parent.parent
    return Grounder(project_root)


def default_grounder() -> Grounder:
    project_root = Path(__file__).resolve().parent.parent
    return _default_grounder(published_version(project_root))

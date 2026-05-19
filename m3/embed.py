"""Text rendering and embedding for KG nodes.

The grounding problem (see plan.md §5) requires that M1's symbol tokens
can find their corresponding KG nodes. We solve it by:

  1. Rendering each node into a canonical text description.
  2. Embedding that description with a sentence model.
  3. Storing (node_id, embedding) in LanceDB.

At query time, M1 emits a symbol vector; LanceDB finds the closest
node_id. Disambiguation happens via the surrounding context.

Embedding model: BAAI/bge-small-en-v1.5 (384-dim, ONNX via FastEmbed).
Chosen because:
  - No torch dependency (smaller install, faster cold-start)
  - 384-dim is enough for the grounding problem at our KG scale
  - Easy to swap for a domain-specific model later (BioBERT, etc.)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

from .schema import KnowledgeGraph


EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIM = 384


@dataclass(frozen=True)
class NodeText:
    """A KG node with its rendered text, ready for embedding."""

    node_id: str
    node_type: str  # "concept" | "property" | "entity" | "defeasible_rule"
    text: str


def _render_concept(kg: KnowledgeGraph, cid: str) -> str:
    c = kg.concepts[cid]
    parts = [c.label]
    if c.subClassOf:
        parents = [kg.concepts[p].label for p in c.subClassOf if p in kg.concepts]
        if parents:
            parts.append("a kind of " + " and ".join(parents).lower())
    if c.description:
        parts.append(c.description.strip().rstrip("."))
    return ". ".join(parts) + "."


def _render_property(kg: KnowledgeGraph, pid: str) -> str:
    p = kg.properties[pid]
    parts = [f"property: {p.label}"]
    if p.description:
        parts.append(p.description.strip().rstrip("."))
    return ". ".join(parts) + "."


def _render_entity(kg: KnowledgeGraph, eid: str) -> str:
    e = kg.entities[eid]
    labels_text = ", ".join(e.labels) if e.labels else eid
    parts = [labels_text]

    cls = kg.concepts.get(e.instanceOf)
    if cls is not None:
        # Render with the concept label + concept description for richer
        # grounding context.
        cls_text = f"a {cls.label.lower()}"
        if cls.description:
            cls_text += f" ({cls.description.strip().rstrip('.')})"
        parts.append(cls_text)

    if e.hasProperty:
        for pa in e.hasProperty:
            p = kg.properties.get(pa.property)
            if p:
                parts.append(f"has {p.label}")
    if e.lacksProperty:
        for pa in e.lacksProperty:
            p = kg.properties.get(pa.property)
            if p:
                parts.append(f"lacks {p.label}")

    if e.abnormalFor:
        for rid in e.abnormalFor:
            r = kg.rules.get(rid)
            if r and r.description:
                parts.append(
                    f"exception to: {r.description.strip().rstrip('.')}"
                )

    if e.description:
        parts.append(e.description.strip().rstrip("."))

    return ". ".join(parts) + "."


def _render_rule(kg: KnowledgeGraph, rid: str) -> str:
    """Render a DefeasibleRule so the grounder can find it from premise
    surface text like 'can fly' or 'birds typically fly'."""
    r = kg.rules[rid]
    ant = kg.concepts.get(r.antecedent_concept)
    ant_label = ant.label.lower() if ant else r.antecedent_concept

    pred_human = r.consequent_predicate.replace("_", " ")
    parts = [
        f"rule {rid}",
        f"default rule: {ant_label} typically {pred_human}"
        if r.strength == "default"
        else f"strict rule: {ant_label} {pred_human}",
        f"consequent predicate: {r.consequent_predicate}",
        f"exception marker: {r.ab_marker}",
    ]
    if r.description:
        parts.append(r.description.strip().rstrip("."))
    return ". ".join(parts) + "."


def render_kg(kg: KnowledgeGraph) -> Iterator[NodeText]:
    """Render every node in the KG to its embeddable text form.

    Ordering is deterministic (sorted IDs) so embeddings + their order
    in LanceDB are reproducible from the same YAML.
    """
    for cid in sorted(kg.concepts):
        yield NodeText(cid, "concept", _render_concept(kg, cid))
    for pid in sorted(kg.properties):
        yield NodeText(pid, "property", _render_property(kg, pid))
    for eid in sorted(kg.entities):
        yield NodeText(eid, "entity", _render_entity(kg, eid))
    for rid in sorted(kg.rules):
        yield NodeText(rid, "defeasible_rule", _render_rule(kg, rid))


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed a batch of texts with BGE-small via FastEmbed.

    Returns a list of 384-dim float vectors. FastEmbed downloads the
    ONNX model on first use (~130MB) and caches it locally.
    """
    from fastembed import TextEmbedding

    model = TextEmbedding(model_name=EMBEDDING_MODEL)
    # generate() returns a generator of numpy arrays; materialize as lists
    # so the downstream Arrow conversion is straightforward.
    return [vec.tolist() for vec in model.embed(texts)]

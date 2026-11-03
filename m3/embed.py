"""Text rendering + BGE-small embeddings for KG nodes. See DOCS.md 2.2.6."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from .schema import (
    BooleanValue,
    EntityValue,
    KnowledgeGraph,
    MeasurementValue,
)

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
    if c.aliases:
        parts.append("also known as " + ", ".join(c.aliases))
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

    for type_id in e.all_types:
        cls = kg.concepts.get(type_id)
        if cls is not None:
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

    for assertion in kg.assertions:
        if assertion.subject != eid:
            continue
        relation = kg.properties[assertion.predicate].label
        value = assertion.object
        if isinstance(value, BooleanValue):
            object_text = str(value.value).lower()
        elif isinstance(value, EntityValue):
            target = kg.entities[value.entity_id]
            object_text = ", ".join(target.labels) if target.labels else target.id
        elif isinstance(value, MeasurementValue):
            object_text = f"{value.value} {value.unit_id}"
        else:
            continue
        claim_text = f"{assertion.polarity} {relation}: {object_text}"
        if assertion.conditions:
            conditions = ", ".join(
                f"{condition.key}={condition.value.model_dump(mode='json')}"
                for condition in assertion.conditions
            )
            claim_text += f" when {conditions}"
        if assertion.validity.kind == "interval":
            start = assertion.validity.valid_from
            end = assertion.validity.valid_to
            start_text = start.value.value if start.state == "date" else start.state
            end_text = end.value.value if end.state == "date" else end.state
            claim_text += f" valid from {start_text} to {end_text}"
        else:
            claim_text += f" ({assertion.validity.kind} validity)"
        parts.append(claim_text)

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
    """Embed texts with BGE-small via FastEmbed. Returns 384-dim float vectors.
    First call downloads the ONNX model (~130MB) into the fastembed cache."""
    from fastembed import TextEmbedding

    model = TextEmbedding(model_name=EMBEDDING_MODEL)
    return [vec.tolist() for vec in model.embed(texts)]

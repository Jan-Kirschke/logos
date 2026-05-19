"""Template-based parser. NL premise -> IR.

This is V1: regex templates over a small grammar of premise forms,
intentionally narrow. The architectural promise is that the IR contract
and the grounding interface stay stable when a fine-tuned LLM eventually
replaces this frontend.

Strict-vs-default heuristic (per plan open question):

  Strict if any of:
    - antecedent is a definitional class word     ("penguins ARE birds")
    - both terms are taxonomy concepts            (concept -> concept)
    - source contains "by definition", "always", "necessarily"

  Defeasible otherwise. Generic plurals ("birds fly") default to defeasible.

When in doubt we prefer defeasible: a wrong-strict rule causes
incorrect monotonic inference, which is worse than a wrong-default that
still admits future overrides.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .grounder import Grounder, GrounderConfig, default_grounder
from .ir import (
    IR,
    DefeasibleUniversal,
    GroundedTerm,
    InstanceFact,
    Predicate,
    PropertyFact,
    StrictUniversal,
    UngroundedPremise,
    UnrecognizedPremise,
)


# ----------------------------------------------------------------------
# Templates -- each yields a partial parse + a name
# ----------------------------------------------------------------------

_STRICT_HINTS = re.compile(
    r"\b(by definition|always|necessarily|jeder einzelne|per definition)\b",
    re.IGNORECASE,
)

# "All birds can fly", "All penguins are birds", "All ostriches cannot fly"
RE_ALL = re.compile(
    r"^all\s+(?P<subject>[a-zA-Z_ ]+?)"
    r"\s+(?:can|are|have|swim|fly|"
    r"can not|cannot|don't|do not|lack|lacks)\s+"
    r"(?P<predicate>.+?)\.?$",
    re.IGNORECASE,
)

# Full "All X are Y" / "All X can Z" / "All X cannot Z" with verb capture
RE_ALL_FULL = re.compile(
    r"^all\s+(?P<subject>[a-zA-Z_ ]+?)\s+"
    r"(?P<verb>can not|cannot|can|are|do not|don't|have|lack|lacks)\s+"
    r"(?P<predicate>.+?)\.?$",
    re.IGNORECASE,
)

# Generic plurals: "Birds fly", "Sparrows can fly", "Penguins cannot fly"
RE_GENERIC = re.compile(
    r"^(?P<subject>[a-zA-Z_]+)\s+"
    r"(?P<verb>can not|cannot|can|do not|don't|are|have|fly|swim|lack|lacks)\s+"
    r"(?P<predicate>.+?)\.?$",
    re.IGNORECASE,
)

# "<Name> is a <Concept>"
RE_INSTANCE = re.compile(
    r"^(?P<name>[A-Za-z_][a-zA-Z0-9_]*)\s+is\s+(?:an?\s+)?(?P<concept>[a-zA-Z_ ]+?)\.?$",
)

# "<Name> has <Property>" / "<Name> lacks <Property>"
RE_PROPERTY = re.compile(
    r"^(?P<name>[A-Za-z_][a-zA-Z0-9_]*)\s+(?P<verb>has|lacks)\s+(?P<prop>.+?)\.?$",
)


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------

@dataclass(frozen=True)
class _ParsedAll:
    subject_surface: str
    verb: str
    predicate_surface: str
    is_negation: bool


def _normalize_plural(noun: str) -> str:
    """Naive depluralization. Good enough for the toy lexicon ('birds' ->
    'bird'). The fine-tuned M1 will obviously do better."""
    n = noun.strip()
    if not n:
        return n
    low = n.lower()
    if low.endswith("ies") and len(low) > 3:
        return n[:-3] + "y"
    if low.endswith("ches") or low.endswith("shes") or low.endswith("xes"):
        return n[:-2]
    if low.endswith("s") and not low.endswith("ss"):
        return n[:-1]
    return n


def _verb_implies_default(verb: str) -> bool:
    """True for verbs whose form is open to exceptions (defeasible)."""
    v = verb.lower()
    # "are" with plain plural subject is usually a default ("birds are warm-blooded"
    # admits the platypus, etc.). "All X are Y" is judged stricter only if BOTH
    # subject and predicate are taxonomy concepts -- handled below.
    return True  # default to defeasible; strictness is upgraded by other signals


def _verb_to_predicate_form(verb: str) -> tuple[str, bool]:
    """Return (predicate_root, is_negation).

    For 'can fly' -> ('fly', False) ... we actually want 'can_fly' because
    that's how the KG names it. Map common verbs to KG-style predicate
    names.
    """
    v = verb.lower().strip()
    if v in ("can not", "cannot"):
        return ("can", True)
    if v in ("do not", "don't"):
        return ("do", True)
    if v == "lacks":
        return ("lacks", True)
    if v == "lack":
        return ("lacks", True)
    return (v, False)


def _surface_to_predicate_text(verb: str, tail: str) -> str:
    """Combine verb + tail into the predicate surface form we will ground.

    Examples:
        "can fly"     -> "can fly"      (ground to flight_ability / can_fly)
        "are warm-blooded" -> "warm-blooded"
        "cannot fly"  -> "fly"          (negation captured separately)
        "have feathers" -> "feathers"
        "lack flight"   -> "flight"
    """
    v = verb.lower().strip()
    tail = tail.strip().rstrip(".")
    if v in ("are", "have", "has", "lack", "lacks", "do not", "don't"):
        return tail
    if v in ("can", "can not", "cannot"):
        return f"can {tail}" if not tail.startswith("can") else tail
    return f"{v} {tail}".strip()


# ----------------------------------------------------------------------
# Main parse
# ----------------------------------------------------------------------

class Parser:
    """Holds the grounder + parsing policy."""

    def __init__(self, grounder: Grounder | None = None) -> None:
        self._g = grounder or default_grounder()

    def parse(self, text: str) -> IR:
        clean = text.strip()
        if not clean:
            return UnrecognizedPremise(source_text=text, hint="empty input")

        for handler in (
            self._parse_all_full,
            self._parse_instance,
            self._parse_property,
            self._parse_generic,
        ):
            ir = handler(clean)
            if ir is not None:
                return ir

        return UnrecognizedPremise(
            source_text=clean,
            hint=(
                "no template matched. supported forms: "
                "'All X are Y', 'All X can Z', 'X are Y', 'Name is a X', "
                "'Name has/lacks Y'"
            ),
        )

    # ----------- template handlers ---------------------------------------

    def _parse_all_full(self, text: str) -> IR | None:
        m = RE_ALL_FULL.match(text)
        if not m:
            return None
        subj_surface = _normalize_plural(m.group("subject"))
        verb = m.group("verb")
        pred_tail = m.group("predicate")
        neg_root, is_neg = _verb_to_predicate_form(verb)

        subj_term = self._g.ground(subj_surface)
        pred_surface = _surface_to_predicate_text(verb, pred_tail)
        pred_term = self._g.ground(pred_surface)

        strict_signal = bool(_STRICT_HINTS.search(text))
        both_concepts = (
            subj_term.node_type == "concept" and pred_term.node_type == "concept"
        )
        is_strict = strict_signal or both_concepts

        return self._build_universal(
            text=text,
            subj_term=subj_term,
            pred_term=pred_term,
            negated=is_neg,
            strict=is_strict,
            template="all-full",
        )

    def _parse_generic(self, text: str) -> IR | None:
        m = RE_GENERIC.match(text)
        if not m:
            return None
        subj_surface = _normalize_plural(m.group("subject"))
        verb = m.group("verb")
        pred_tail = m.group("predicate")
        _root, is_neg = _verb_to_predicate_form(verb)

        subj_term = self._g.ground(subj_surface)
        pred_surface = _surface_to_predicate_text(verb, pred_tail)
        pred_term = self._g.ground(pred_surface)

        # Generic plural is always defeasible.
        return self._build_universal(
            text=text,
            subj_term=subj_term,
            pred_term=pred_term,
            negated=is_neg,
            strict=bool(_STRICT_HINTS.search(text)),
            template="generic",
        )

    def _parse_instance(self, text: str) -> IR | None:
        m = RE_INSTANCE.match(text)
        if not m:
            return None
        name = m.group("name")
        concept_surface = m.group("concept").strip()

        # Try to ground the name. If unknown, we treat it as a NEW entity.
        ent_term = self._g.ground(name, GrounderConfig(node_type_filter="entity"))
        if ent_term.symbol_id is None:
            # Mark as new entity rather than ungrounded -- it's a fact, not a query.
            ent_term = GroundedTerm(
                surface=name, symbol_id=None, node_type="entity",
                confidence=0.0, candidates=ent_term.candidates,
            )

        concept_term = self._g.ground(
            concept_surface, GrounderConfig(node_type_filter="concept")
        )
        if concept_term.symbol_id is None:
            return UngroundedPremise(
                template_matched="instance",
                ungrounded_terms=[concept_term],
                partial_ir={"entity": ent_term.model_dump()},
                source_text=text,
            )

        return InstanceFact(
            entity=ent_term,
            concept=Predicate(term=concept_term, args=[name.lower()]),
            source_text=text,
            parse_confidence=min(1.0, concept_term.confidence),
        )

    def _parse_property(self, text: str) -> IR | None:
        m = RE_PROPERTY.match(text)
        if not m:
            return None
        name = m.group("name")
        verb = m.group("verb").lower()
        prop_surface = m.group("prop").strip()

        ent_term = self._g.ground(name, GrounderConfig(node_type_filter="entity"))
        prop_term = self._g.ground(
            prop_surface, GrounderConfig(node_type_filter="property")
        )

        ungrounded = [t for t in (ent_term, prop_term) if t.symbol_id is None]
        if ungrounded:
            return UngroundedPremise(
                template_matched="property",
                ungrounded_terms=ungrounded,
                partial_ir={
                    "entity": ent_term.model_dump(),
                    "property": prop_term.model_dump(),
                    "polarity": "has" if verb == "has" else "lacks",
                },
                source_text=text,
            )

        return PropertyFact(
            entity=ent_term,
            property=prop_term,
            polarity="has" if verb == "has" else "lacks",
            source_text=text,
            parse_confidence=min(ent_term.confidence, prop_term.confidence),
        )

    # ----------- universal builder ---------------------------------------

    def _build_universal(
        self,
        *,
        text: str,
        subj_term: GroundedTerm,
        pred_term: GroundedTerm,
        negated: bool,
        strict: bool,
        template: str,
    ) -> IR:
        ungrounded = [t for t in (subj_term, pred_term) if t.symbol_id is None]
        if ungrounded:
            return UngroundedPremise(
                template_matched=template,
                ungrounded_terms=ungrounded,
                partial_ir={
                    "subject": subj_term.model_dump(),
                    "predicate": pred_term.model_dump(),
                    "negated": negated,
                    "strict": strict,
                },
                source_text=text,
            )

        antecedent = Predicate(term=subj_term, args=["x"])
        consequent = Predicate(term=pred_term, args=["x"], negated=negated)
        confidence = min(subj_term.confidence, pred_term.confidence)

        if strict:
            return StrictUniversal(
                var="x",
                antecedent=antecedent,
                consequent=consequent,
                source_text=text,
                parse_confidence=confidence,
            )

        return DefeasibleUniversal(
            var="x",
            antecedent=antecedent,
            consequent=consequent,
            rule_id_hint=None,
            source_text=text,
            parse_confidence=confidence,
        )


def parse(text: str) -> IR:
    """Convenience: parse with the default singleton grounder."""
    return Parser().parse(text)

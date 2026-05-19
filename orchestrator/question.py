"""Parse a NL yes/no question into (predicate_surface, entity_surface).

V1 grammar (English + minimal German for the canonical Pinguin test):

  Can <name> <verb-phrase>?     -> surface "can <verb-phrase>"
  Does/Do <name> <pred>?        -> surface "<pred>"     (likely a rule name)
  Is <name> a <concept>?        -> surface "<concept>"
  Has/Have <name> <property>?   -> surface "<property>"
  Kann <name> <verb>?           -> German -> English verb, surface "can <verb>"
  Fliegt <name>?                -> surface "can fly"

Surface strings are intentionally close to the lexicon keys the grounder
knows ('can fly', 'can_fly', 'live_birth' map to the corresponding rule
nodes via the M3 LanceDB index and M1 lexicon).
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ParsedQuestion:
    predicate_surface: str
    entity_surface: str
    raw: str


# --- English ---------------------------------------------------------------

RE_CAN = re.compile(
    r"^can\s+(?P<entity>[A-Za-z_][A-Za-z0-9_]*)\s+(?P<predicate>[^?]+?)\??$",
    re.IGNORECASE,
)
RE_DOES = re.compile(
    r"^(?:does|do)\s+(?P<entity>[A-Za-z_][A-Za-z0-9_]*)\s+(?P<predicate>[^?]+?)\??$",
    re.IGNORECASE,
)
RE_IS_A = re.compile(
    r"^is\s+(?P<entity>[A-Za-z_][A-Za-z0-9_]*)\s+(?:an?\s+)?(?P<predicate>[^?]+?)\??$",
    re.IGNORECASE,
)
RE_HAS = re.compile(
    r"^(?:has|have)\s+(?P<entity>[A-Za-z_][A-Za-z0-9_]*)\s+(?P<predicate>[^?]+?)\??$",
    re.IGNORECASE,
)

# --- German (just enough to support the canonical Pinguin test) -----------

RE_KANN = re.compile(
    r"^kann\s+(?P<entity>[A-Za-z_][A-Za-z0-9_]*)\s+(?P<predicate>[^?]+?)\??$",
    re.IGNORECASE,
)
RE_FLIEGT = re.compile(
    r"^(?:fliegt|kann_fliegen)\s+(?P<entity>[A-Za-z_][A-Za-z0-9_]*)\??$",
    re.IGNORECASE,
)


# Minimal German verb -> English mapping so an English-only embedder
# (BGE-small) doesn't trip on the Pinguin test.
_DE_TO_EN_VERBS: dict[str, str] = {
    "fliegen": "fly",
    "schwimmen": "swim",
    "atmen": "breathe",
}


def _german_verb_to_english(verb: str) -> str:
    return _DE_TO_EN_VERBS.get(verb.strip().lower(), verb)


def _strip_punct(s: str) -> str:
    return s.strip().rstrip(".?!")


def parse_question(text: str) -> ParsedQuestion | None:
    """Return a ParsedQuestion or None if the text is out of grammar."""
    clean = text.strip()
    if not clean:
        return None

    # 1. "Can X Y?"  -> surface "can Y" (let grounder find can_fly/can_*)
    m = RE_CAN.match(clean)
    if m:
        verb = _strip_punct(m.group("predicate"))
        return ParsedQuestion(
            predicate_surface=f"can {verb}" if not verb.lower().startswith("can ") else verb,
            entity_surface=m.group("entity").strip(),
            raw=clean,
        )

    # 2. "Does/Do X Y?" -> surface Y as-is (Y is usually a rule consequent
    #    like "live_birth" or a property like "swims")
    m = RE_DOES.match(clean)
    if m:
        return ParsedQuestion(
            predicate_surface=_strip_punct(m.group("predicate")),
            entity_surface=m.group("entity").strip(),
            raw=clean,
        )

    # 3. "Is X a Y?"
    m = RE_IS_A.match(clean)
    if m:
        return ParsedQuestion(
            predicate_surface=_strip_punct(m.group("predicate")),
            entity_surface=m.group("entity").strip(),
            raw=clean,
        )

    # 4. "Has X Y?"
    m = RE_HAS.match(clean)
    if m:
        return ParsedQuestion(
            predicate_surface=_strip_punct(m.group("predicate")),
            entity_surface=m.group("entity").strip(),
            raw=clean,
        )

    # 5. German: "Kann X fliegen?"
    m = RE_KANN.match(clean)
    if m:
        verb_de = _strip_punct(m.group("predicate"))
        verb_en = _german_verb_to_english(verb_de)
        return ParsedQuestion(
            predicate_surface=f"can {verb_en}",
            entity_surface=m.group("entity").strip(),
            raw=clean,
        )

    # 6. German: "Fliegt X?"
    m = RE_FLIEGT.match(clean)
    if m:
        return ParsedQuestion(
            predicate_surface="can fly",
            entity_surface=m.group("entity").strip(),
            raw=clean,
        )

    return None

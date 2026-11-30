"""NL yes/no question -> (predicate_surface, entity_surface). See DOCS.md 2.5.1."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ParsedQuestion:
    predicate_surface: str
    entity_surface: str
    raw: str


_ENTITY_PATTERN = r"[\w][\w\s.\-']*?"
_CLAUSE_CONNECTORS_RE = re.compile(
    r"\b(?:and|or|und|oder|if|when|while|because|unless|weil|wenn|obwohl|but|aber|dass)\b",
    re.IGNORECASE,
)
_GLOBAL_CLAUSE_RE = re.compile(
    r"[,;]|\b(?:if|when|while|because|unless|weil|wenn|obwohl)\b",
    re.IGNORECASE,
)

# --- Explicit / unary patterns ---------------------------------------------

RE_FLIEGT = re.compile(
    rf"^(?:fliegt|kann_fliegen)\s+(?P<entity>{_ENTITY_PATTERN})\s*\??$",
    re.IGNORECASE,
)
RE_SCHWIMMT = re.compile(
    rf"^(?:schwimmt|kann_schwimmen)\s+(?P<entity>{_ENTITY_PATTERN})\s*\??$",
    re.IGNORECASE,
)
RE_IS_ARTICLE = re.compile(
    rf"^is\s+(?P<entity>{_ENTITY_PATTERN})\s+(?:an?)\s+(?P<predicate>[^?]+?)\??$",
    re.IGNORECASE,
)
RE_IST_ARTICLE = re.compile(
    rf"^ist\s+(?P<entity>{_ENTITY_PATTERN})\s+(?:ein(?:e[nmrs]?)?)\s+(?P<predicate>[^?]+?)\??$",
    re.IGNORECASE,
)

# --- Trailing-predicate patterns (entity may contain spaces) ---------------

RE_CAN_BODY = re.compile(r"^can\s+(?P<body>[^?]+?)\??$", re.IGNORECASE)
RE_KANN_BODY = re.compile(r"^kann\s+(?P<body>[^?]+?)\??$", re.IGNORECASE)
RE_DOES_BODY = re.compile(r"^(?:does|do)\s+(?P<body>[^?]+?)\??$", re.IGNORECASE)
RE_HAS_BODY = re.compile(r"^(?:has|have)\s+(?P<body>[^?]+?)\??$", re.IGNORECASE)
RE_HAT_BODY = re.compile(r"^(?:hat|haben)\s+(?P<body>[^?]+?)\??$", re.IGNORECASE)
RE_IS_BODY = re.compile(r"^(?:is|ist)\s+(?P<body>[^?]+?)\??$", re.IGNORECASE)


_MULTI_WORD_PREDICATES: list[tuple[str, str]] = sorted(
    [
        ("solid at room temp", "solid_at_room_temp"),
        ("biologically essential", "biologically_essential"),
        ("amphibious capability", "amphibious_capability"),
        ("insulates electricity", "insulates_electricity"),
        ("insulate electricity", "insulates_electricity"),
        ("electric powertrain", "electric_powertrain"),
        ("elektrischer antrieb", "electric_powertrain"),
        ("treibstoff verbrennen", "burns_fuel"),
        ("kraftstoff verbrennen", "burns_fuel"),
        ("treibstoff verbrauchen", "burns_fuel"),
        ("ability to swim", "swims"),
        ("ability to fly", "flight_ability"),
        ("flight ability", "flight_ability"),
        ("breathes water", "breathes_water"),
        ("breathe water", "breathes_water"),
        ("wasser atmen", "breathes_water"),
        ("strom isolieren", "insulates_electricity"),
        ("lebend gebären", "live_birth"),
        ("warm-blooded", "warm_blooded"),
        ("warm blooded", "warm_blooded"),
        ("cold-blooded", "cold_blooded"),
        ("cold blooded", "cold_blooded"),
        ("burns fuel", "burns_fuel"),
        ("burn fuel", "burns_fuel"),
        ("has wheels", "has_wheels"),
        ("have wheels", "has_wheels"),
        ("räder haben", "has_wheels"),
        ("hat räder", "has_wheels"),
        ("live birth", "live_birth"),
        ("lays eggs", "lays_eggs"),
        ("lay eggs", "lays_eggs"),
        ("eier legen", "lays_eggs"),
        ("legt eier", "lays_eggs"),
        ("can fly", "can fly"),
    ],
    key=lambda item: len(item[0]),
    reverse=True,
)

_CANONICAL_PREDICATES = {
    "can_fly",
    "can fly",
    "swims",
    "flight_ability",
    "lays_eggs",
    "venomous",
    "cold_blooded",
    "warm_blooded",
    "biologically_essential",
    "radioactive",
    "electric_powertrain",
    "amphibious_capability",
    "live_birth",
    "oviparous",
    "breathes_water",
    "solid_at_room_temp",
    "insulates_electricity",
    "has_wheels",
    "burns_fuel",
}

_DE_TO_EN_VERBS: dict[str, str] = {
    "fliegen": "fly",
    "schwimmen": "swim",
    "atmen": "breathe",
    "brennen": "burn",
    "verbrennen": "burn",
    "isolieren": "insulate",
    "legen": "lay",
    "leiten": "conduct",
}

_DE_TO_EN_PREDICATES: dict[str, str] = {
    "fliegt": "can fly",
    "fliegen": "can fly",
    "schwimmt": "swims",
    "schwimmen": "swims",
    "schwimmfähig": "swims",
    "schwimmfähigkeit": "swims",
    "flugfähig": "flight_ability",
    "flugfähigkeit": "flight_ability",
    "kaltblütig": "cold_blooded",
    "giftig": "venomous",
    "radioaktiv": "radioactive",
    "lebendgeburt": "live_birth",
    "lebendgebärend": "live_birth",
    "eierlegend": "lays_eggs",
    "elektroantrieb": "electric_powertrain",
    "amphibisch": "amphibious_capability",
    "brennt": "burns_fuel",
    "verbrennt": "burns_fuel",
    "isoliert": "insulates_electricity",
    "isolierend": "insulates_electricity",
}


def _german_verb_to_english(verb: str) -> str:
    return _DE_TO_EN_VERBS.get(verb.strip().lower(), verb.strip())


def _strip_punct(s: str) -> str:
    return s.strip().rstrip(".?!")


def _normalize_whitespace(s: str) -> str:
    return " ".join(s.strip().split())


def _valid_entity_and_predicate(entity: str, predicate: str) -> bool:
    if not entity or not predicate:
        return False
    if _CLAUSE_CONNECTORS_RE.search(entity) or _CLAUSE_CONNECTORS_RE.search(predicate):
        return False
    if not re.match(r"^[\w]", entity):
        return False
    return True


def _normalize_predicate(raw_predicate: str, mode: str) -> str:
    pred = _strip_punct(raw_predicate)
    low = pred.lower()

    for phrase, mapped in _MULTI_WORD_PREDICATES:
        if low == phrase:
            return mapped

    if mode in {"can", "kann"}:
        if mode == "kann":
            pred = _german_verb_to_english(pred)
            low = pred.lower()
        if low == "swim":
            return "swims"
        if low in _CANONICAL_PREDICATES:
            return pred if low == pred else low
        return f"can {pred}" if not low.startswith("can ") else pred

    if low in _DE_TO_EN_PREDICATES:
        return _DE_TO_EN_PREDICATES[low]

    return pred


def _split_trailing_body(body: str, mode: str) -> tuple[str, str] | None:
    cleaned_body = _strip_punct(body)
    if not cleaned_body:
        return None

    # Handle "Does/Do <entity> have <predicate>?"
    if mode == "does":
        have_match = re.match(
            r"^(?P<entity>.+?)\s+have\s+(?P<predicate>.+)$",
            cleaned_body,
            re.IGNORECASE,
        )
        if have_match:
            entity = _normalize_whitespace(have_match.group("entity"))
            raw_pred = _strip_punct(have_match.group("predicate"))
            pred = _normalize_predicate(raw_pred, mode)
            if _valid_entity_and_predicate(entity, raw_pred):
                return entity, pred

    low_body = cleaned_body.lower()
    for suffix, mapped in _MULTI_WORD_PREDICATES:
        marker = f" {suffix}"
        if low_body.endswith(marker) and len(cleaned_body) > len(marker):
            entity = _normalize_whitespace(cleaned_body[: -len(marker)])
            if _valid_entity_and_predicate(entity, suffix):
                return entity, mapped

    parts = cleaned_body.rsplit(None, 1)
    if len(parts) != 2:
        return None
    entity = _normalize_whitespace(parts[0])
    raw_pred = _strip_punct(parts[1])
    if not _valid_entity_and_predicate(entity, raw_pred):
        return None
    return entity, _normalize_predicate(raw_pred, mode)


def candidate_question_splits(text: str) -> list[ParsedQuestion]:
    """Return alternative (entity, predicate) splits for multi-word trailing bodies."""
    clean = text.strip()
    if not clean or _GLOBAL_CLAUSE_RE.search(clean):
        return []
    if clean.count("?") > 1 or ("?" in clean[:-1]):
        return []

    for regex, mode in (
        (RE_CAN_BODY, "can"),
        (RE_KANN_BODY, "kann"),
        (RE_DOES_BODY, "does"),
        (RE_HAS_BODY, "has"),
        (RE_HAT_BODY, "hat"),
        (RE_IS_BODY, "is"),
    ):
        m = regex.match(clean)
        if not m:
            continue
        words = _strip_punct(m.group("body")).split()
        if len(words) < 3:
            return []
        out: list[ParsedQuestion] = []
        seen: set[tuple[str, str]] = set()
        for split_idx in range(len(words) - 1, 0, -1):
            entity = _normalize_whitespace(" ".join(words[:split_idx]))
            raw_pred = " ".join(words[split_idx:])
            if not _valid_entity_and_predicate(entity, raw_pred):
                continue
            pred = _normalize_predicate(raw_pred, mode)
            key = (entity, pred)
            if key not in seen:
                seen.add(key)
                out.append(ParsedQuestion(predicate_surface=pred, entity_surface=entity, raw=clean))
        return out
    return []


def parse_question(text: str) -> ParsedQuestion | None:
    """Return a ParsedQuestion or None if the text is out of grammar."""
    clean = text.strip()
    if not clean:
        return None
    if clean.count("?") > 1 or ("?" in clean[:-1]):
        return None
    if _GLOBAL_CLAUSE_RE.search(clean):
        return None

    # 1. Unary German patterns: "Fliegt X?", "Schwimmt X?"
    m = RE_FLIEGT.match(clean)
    if m:
        entity = _normalize_whitespace(_strip_punct(m.group("entity")))
        if _valid_entity_and_predicate(entity, "can fly"):
            return ParsedQuestion(predicate_surface="can fly", entity_surface=entity, raw=clean)
        return None

    m = RE_SCHWIMMT.match(clean)
    if m:
        entity = _normalize_whitespace(_strip_punct(m.group("entity")))
        if _valid_entity_and_predicate(entity, "swims"):
            return ParsedQuestion(predicate_surface="swims", entity_surface=entity, raw=clean)
        return None

    # 2. Article-anchored patterns: "Is X a Y?", "Ist X ein/eine Y?"
    for article_re in (RE_IS_ARTICLE, RE_IST_ARTICLE):
        m = article_re.match(clean)
        if m:
            entity = _normalize_whitespace(m.group("entity"))
            raw_pred = _strip_punct(m.group("predicate"))
            if not _valid_entity_and_predicate(entity, raw_pred):
                return None
            return ParsedQuestion(
                predicate_surface=_normalize_predicate(raw_pred, "is"),
                entity_surface=entity,
                raw=clean,
            )

    # 3. Trailing-predicate English/German patterns
    for regex, mode in (
        (RE_CAN_BODY, "can"),
        (RE_KANN_BODY, "kann"),
        (RE_DOES_BODY, "does"),
        (RE_HAS_BODY, "has"),
        (RE_HAT_BODY, "hat"),
        (RE_IS_BODY, "is"),
    ):
        m = regex.match(clean)
        if m:
            split = _split_trailing_body(m.group("body"), mode)
            if split is None:
                return None
            entity, predicate = split
            return ParsedQuestion(
                predicate_surface=predicate,
                entity_surface=entity,
                raw=clean,
            )

    return None

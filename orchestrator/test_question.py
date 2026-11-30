from __future__ import annotations

import pytest

from m1.grounder import GrounderConfig
from orchestrator import pipeline
from orchestrator.question import candidate_question_splits, parse_question


@pytest.mark.parametrize(
    ("question", "expected_entity", "expected_predicate"),
    [
        # Existing ASCII forms
        ("Can pingu fly?", "pingu", "can fly"),
        ("Does perry live_birth?", "perry", "live_birth"),
        ("Does rex flight_ability?", "rex", "flight_ability"),
        ("Is pingu a bird?", "pingu", "bird"),
        ("Has pingu swims?", "pingu", "swims"),
        ("Kann pingu fliegen?", "pingu", "can fly"),
        ("Fliegt pingu?", "pingu", "can fly"),
        # Multi-word, hyphenated, and Unicode/umlaut entities
        ("Can white stork fly?", "white stork", "can fly"),
        ("Can Airbus A320 fly?", "Airbus A320", "can fly"),
        ("Does VW Golf electric_powertrain?", "VW Golf", "electric_powertrain"),
        ("Does VW Golf burn fuel?", "VW Golf", "burns_fuel"),
        ("Does honeybee have flight_ability?", "honeybee", "flight_ability"),
        ("Does white stork have flight ability?", "white stork", "flight_ability"),
        ("Is white stork a bird?", "white stork", "bird"),
        ("Has Coca-Cola F-16?", "Coca-Cola", "F-16"),
        # Expanded German forms and DE->EN mappings
        ("Kann chicken_hen fliegen?", "chicken_hen", "can fly"),
        ("Fliegt Weißer Hai?", "Weißer Hai", "can fly"),
        ("Schwimmt Großer Tümmler?", "Großer Tümmler", "swims"),
        ("Schwimmt pingu?", "pingu", "swims"),
        ("Kann Großer Tümmler schwimmen?", "Großer Tümmler", "swims"),
        ("Kann Weißer Hai Wasser atmen?", "Weißer Hai", "breathes_water"),
        ("Ist chicken_hen ein bird?", "chicken_hen", "bird"),
        ("Ist Großer Tümmler ein Delfin?", "Großer Tümmler", "Delfin"),
        ("Hat pingu swims?", "pingu", "swims"),
        ("Hat Großer Tümmler live_birth?", "Großer Tümmler", "live_birth"),
        ("Hat VW Golf Elektroantrieb?", "VW Golf", "electric_powertrain"),
        ("Ist pingu kaltblütig?", "pingu", "cold_blooded"),
    ],
)
def test_parse_question_supports_en_de_and_multiword_entities(
    question: str, expected_entity: str, expected_predicate: str
):
    parsed = parse_question(question)

    assert parsed is not None
    assert parsed.entity_surface == expected_entity
    assert parsed.predicate_surface == expected_predicate


@pytest.mark.parametrize(
    "invalid",
    [
        "",
        "   ",
        "Tell me about pingu",
        "Why does bee fly?",
        "Are male penguins taller than female penguins?",
        "Does bee fly and have wings?",
        "Can pingu fly or swim?",
        "Can white stork fly if it rains?",
        "Fliegt pingu, oder schwimmt er?",
        "Can fly?",
    ],
)
def test_parse_question_rejects_out_of_grammar_and_multi_clause_inputs(invalid: str):
    assert parse_question(invalid) is None


def test_real_domain_entities_ground_deterministically_offline(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    orc = pipeline.Orchestrator()

    expected = [
        ("Can chicken fly?", "chicken_hen", "birds_fly"),
        ("Can white stork fly?", "white_stork", "birds_fly"),
        ("Does VW Golf electric_powertrain?", "golf_car", "electric_powertrain"),
        ("Does VW Golf burns_fuel?", "golf_car", "motor_vehicles_burn_fuel"),
        ("Schwimmt Großer Tümmler?", "bottlenose_dolphin", "swims"),
    ]
    for question, exp_ent, exp_pred in expected:
        trace = pipeline.Trace(question=question)
        surfaces = orc._parse_question_surfaces(question, trace)
        assert surfaces is not None
        ent_term, pred_term = orc._ground_surfaces(
            surfaces[0], surfaces[1], trace, question=question
        )
        assert ent_term.symbol_id == exp_ent
        assert pred_term.symbol_id == exp_pred

    shark = orc._grounder.ground("Weißer Hai", GrounderConfig(node_type_filter="entity"))
    assert shark.symbol_id == "great_white"


def test_orchestrator_disambiguates_unique_multiword_split_when_primary_fails(monkeypatch):
    from m1.ir import GroundedTerm

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    class _SplitGrounder:
        def ground(self, surface, config=None, context=None):
            if config is not None and config.node_type_filter == "entity":
                if surface == "White Stork":
                    return GroundedTerm(
                        surface=surface, symbol_id="white_stork", node_type="entity", confidence=1.0
                    )
                return GroundedTerm(surface=surface, symbol_id=None, node_type=None, confidence=0.0)
            if surface == "soaring flight":
                return GroundedTerm(
                    surface=surface, symbol_id="flight_ability", node_type="property", confidence=1.0
                )
            return GroundedTerm(surface=surface, symbol_id=None, node_type=None, confidence=0.0)

    question = "Does White Stork soaring flight?"
    splits = candidate_question_splits(question)
    assert any(
        s.entity_surface == "White Stork" and s.predicate_surface == "soaring flight"
        for s in splits
    )

    orc = pipeline.Orchestrator(grounder=_SplitGrounder())
    trace = pipeline.Trace(question=question)
    surfaces = orc._parse_question_surfaces(question, trace)
    assert surfaces is not None
    ent_term, pred_term = orc._ground_surfaces(surfaces[0], surfaces[1], trace, question=question)
    assert ent_term.symbol_id == "white_stork"
    assert pred_term.symbol_id == "flight_ability"

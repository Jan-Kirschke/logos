from __future__ import annotations

from datetime import UTC, datetime

import clingo

from m3 import tools
from m3.build_asp import materialize_asp
from m3.schema import (
    Assertion,
    AssertionRevision,
    BooleanValue,
    Concept,
    DefeasibleRule,
    Entity,
    KnowledgeGraph,
    Property,
    PropertyAssertion,
    TimelessValidity,
)
from m3.symbolic import evaluate_predicate_models


def test_symbolic_evaluation_requires_agreement_across_stable_models():
    disagree = evaluate_predicate_models(
        [{"can_fly(bee)"}, {"negative_predicate(can_fly,bee)"}], "can_fly", "bee"
    )
    absent = evaluate_predicate_models([set()], "can_fly", "bee")
    conflict = evaluate_predicate_models(
        [{"can_fly(bee)", "negative_predicate(can_fly,bee)"}], "can_fly", "bee"
    )

    assert disagree.truth_status == "unknown"
    assert disagree.holds is None
    assert disagree.model_statuses == ["confirmed", "refuted"]
    assert absent.truth_status == "unknown"
    assert conflict.truth_status == "conflicted"
    assert conflict.holds is None


def test_tools_query_does_not_choose_an_arbitrary_stable_model(tmp_path, monkeypatch):
    build = tmp_path / "build"
    build.mkdir()
    (build / "program.lp").write_text(
        "{ can_fly(bee) }.\n"
        "{ negative_predicate(can_fly,bee) }.\n"
        "#show can_fly/1.\n"
        "#show negative_predicate/2.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(tools, "_project_root", lambda: tmp_path)

    result = tools.query("can_fly", "bee")

    assert result["truth_status"] == "unknown"
    assert result["holds"] is None
    assert set(result["model_statuses"]) == {
        "confirmed", "refuted", "conflicted", "unknown"
    }


def test_asp_keeps_explicit_conflict_and_blocked_default_unknown(tmp_path, monkeypatch):
    published_conflict = Assertion(
        subject="review_conflict",
        predicate="can_fly",
        object=BooleanValue(value=True),
        validity=TimelessValidity(),
    )
    kg = KnowledgeGraph(
        concepts={"bird": Concept(id="bird", label="Bird")},
        properties={
            "flight_ability": Property(id="flight_ability", label="flight ability"),
            "can_fly": Property(id="can_fly", label="can fly"),
        },
        rules={
            "birds_fly": DefeasibleRule(
                id="birds_fly",
                antecedent_concept="bird",
                ab_marker="ab_fly",
                consequent_predicate="can_fly",
            )
        },
        entities={
            "ordinary": Entity(id="ordinary", instanceOf="bird"),
            "blocked": Entity(
                id="blocked", instanceOf="bird", abnormalFor=["birds_fly"]
            ),
            "refuted": Entity(id="refuted", instanceOf="bird"),
            "conflicted": Entity(id="conflicted", instanceOf="bird"),
            "review_conflict": Entity(id="review_conflict", instanceOf="bird"),
            "weighted": Entity(
                id="weighted",
                instanceOf="bird",
                hasProperty=[PropertyAssertion(property="flight_ability", confidence=0.1)],
                lacksProperty=[PropertyAssertion(property="flight_ability", confidence=0.9)],
            ),
        },
        assertions=[
            Assertion(
                subject="refuted",
                predicate="can_fly",
                object=BooleanValue(value=True),
                polarity="negative",
                validity=TimelessValidity(),
            ),
            Assertion(
                subject="conflicted",
                predicate="can_fly",
                object=BooleanValue(value=True),
                validity=TimelessValidity(),
            ),
            Assertion(
                subject="conflicted",
                predicate="can_fly",
                object=BooleanValue(value=True),
                polarity="negative",
                validity=TimelessValidity(),
            ),
            published_conflict,
        ],
        revisions=[
            AssertionRevision(
                assertion_id=published_conflict.id,
                recorded_at=datetime(2026, 1, 1, tzinfo=UTC),
                decision="conflicted",
                reason="Evidence for the assertion remains contested.",
            )
        ],
    )
    program = materialize_asp(kg)
    build = tmp_path / "build"
    build.mkdir()
    (build / "program.lp").write_text(program, encoding="utf-8")
    monkeypatch.setattr(tools, "_project_root", lambda: tmp_path)
    monkeypatch.setattr(tools, "_kg", lambda: kg)
    control = clingo.Control(["--warn=none"])
    control.add("base", [], program)
    control.ground([("base", [])])
    models: list[set[str]] = []
    control.solve(
        on_model=lambda model: models.append(
            {str(symbol) for symbol in model.symbols(shown=True)}
        )
    )

    assert ":~" not in program
    assert "#show positive_support/3." in program
    assert "not negative_predicate(can_fly, X)" in program
    assert len(models) == 1
    assert evaluate_predicate_models(models, "can_fly", "ordinary").truth_status == "confirmed"
    assert evaluate_predicate_models(models, "can_fly", "blocked").truth_status == "unknown"
    assert evaluate_predicate_models(models, "can_fly", "refuted").truth_status == "refuted"
    assert evaluate_predicate_models(models, "can_fly", "conflicted").truth_status == "conflicted"
    assert evaluate_predicate_models(
        models, "can_fly", "review_conflict"
    ).truth_status == "conflicted"
    assert "can_fly(review_conflict)" not in models[0]
    assert evaluate_predicate_models(
        models, "has_flight_ability", "weighted"
    ).truth_status == "conflicted"

    inferred = tools.query("can_fly", "ordinary")
    explicit_negative = tools.query("can_fly", "refuted")
    assert inferred["origin"]["rule_ids"] == ["birds_fly"]
    assert explicit_negative["origin"]["assertion_ids"] == [
        next(item.id for item in kg.assertions if item.subject == "refuted")
    ]

from __future__ import annotations

from pathlib import Path

import pytest

from m3.schema import Concept, DefeasibleRule, Entity, KnowledgeGraph
from lnn import samples, train


def _kg() -> KnowledgeGraph:
    return KnowledgeGraph(
        concepts={"animal": Concept(id="animal", label="Animal")},
        rules={
            "animals_fly": DefeasibleRule(
                id="animals_fly",
                antecedent_concept="animal",
                ab_marker="ab_fly",
                consequent_predicate="can_fly",
            )
        },
        entities={
            "bee": Entity(id="bee", instanceOf="animal"),
            "refuted": Entity(id="refuted", instanceOf="animal"),
            "conflicted": Entity(id="conflicted", instanceOf="animal"),
            "unknown": Entity(id="unknown", instanceOf="animal"),
        },
    )


def test_samples_exclude_unknown_and_conflicted_defaults(monkeypatch, tmp_path):
    monkeypatch.setattr(samples, "load_kg", lambda root: _kg())
    monkeypatch.setattr(
        samples,
        "_stable_model",
        lambda path: {
            "can_fly": {"bee", "conflicted"},
            "positive_support": {"can_fly,bee,assertion_1"},
            "negative_support": {"can_fly,refuted,assertion_2"},
            "conflicted_predicate": {"can_fly,conflicted"},
        },
    )
    (tmp_path / "build").mkdir()
    (tmp_path / "build/program.lp").write_text("", encoding="utf-8")

    generated = samples.generate_samples(tmp_path)

    assert {(item.entity, item.truth_status) for item in generated} == {
        ("bee", "confirmed"),
        ("refuted", "refuted"),
    }


def test_training_is_unavailable_without_two_safe_label_classes(monkeypatch, tmp_path):
    monkeypatch.setattr(train, "generate_samples", lambda *args, **kwargs: [])

    with pytest.raises(train.TrainingUnavailable):
        train.train(tmp_path)

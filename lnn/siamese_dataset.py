"""Synthetic dataset of logically equivalent and non-equivalent formula pairs.

Used to train the Siamese logic embedding space.
"""

from __future__ import annotations

from .lir import LIRNode


def get_logical_pairs() -> list[tuple[LIRNode, LIRNode, float]]:
    """Return a list of (formula_a, formula_b, label) tuples.

    label: 1.0 if formula_a is logically equivalent to formula_b,
           0.0 otherwise.
    """
    # Create variables
    p = LIRNode.atom("P")
    q = LIRNode.atom("Q")
    r = LIRNode.atom("R")

    not_p = LIRNode.negate(p)
    not_q = LIRNode.negate(q)

    pairs: list[tuple[LIRNode, LIRNode, float]] = []

    # ==================================================================
    # 1. Logically Equivalent Pairs (Label = 1.0)
    # ==================================================================

    # Double Negation
    pairs.append((p, LIRNode.negate(not_p), 1.0))
    pairs.append((q, LIRNode.negate(not_q), 1.0))

    # De Morgan's Law 1: ¬(P ∧ Q) ≡ ¬P ∨ ¬Q
    pairs.append((
        LIRNode.negate(LIRNode.conjunct(p, q)),
        LIRNode.disjunct(not_p, not_q),
        1.0
    ))

    # De Morgan's Law 2: ¬(P ∨ Q) ≡ ¬P ∧ ¬Q
    pairs.append((
        LIRNode.negate(LIRNode.disjunct(p, q)),
        LIRNode.conjunct(not_p, not_q),
        1.0
    ))

    # Implication to Disjunction: P → Q ≡ ¬P ∨ Q
    pairs.append((
        LIRNode.implies(p, q),
        LIRNode.disjunct(not_p, q),
        1.0
    ))

    # Commutativity of Conjunction: P ∧ Q ≡ Q ∧ P
    pairs.append((
        LIRNode.conjunct(p, q),
        LIRNode.conjunct(q, p),
        1.0
    ))

    # Commutativity of Disjunction: P ∨ Q ≡ Q ∨ P
    pairs.append((
        LIRNode.disjunct(p, q),
        LIRNode.disjunct(q, p),
        1.0
    ))

    # Contraposition: P → Q ≡ ¬Q → ¬P
    pairs.append((
        LIRNode.implies(p, q),
        LIRNode.implies(not_q, not_p),
        1.0
    ))

    # Idempotence: P ∧ P ≡ P
    pairs.append((LIRNode.conjunct(p, p), p, 1.0))
    # Idempotence of Disjunction: P ∨ P ≡ P
    pairs.append((LIRNode.disjunct(p, p), p, 1.0))

    # Distributivity: P ∧ (Q ∨ R) ≡ (P ∧ Q) ∨ (P ∧ R)
    pairs.append((
        LIRNode.conjunct(p, LIRNode.disjunct(q, r)),
        LIRNode.disjunct(LIRNode.conjunct(p, q), LIRNode.conjunct(p, r)),
        1.0
    ))

    # Equivalence: P ↔ Q ≡ (P → Q) ∧ (Q → P)
    pairs.append((
        LIRNode.equiv(p, q),
        LIRNode.conjunct(LIRNode.implies(p, q), LIRNode.implies(q, p)),
        1.0
    ))

    # ==================================================================
    # 2. Logically Non-Equivalent Pairs (Label = 0.0)
    # ==================================================================

    # Negation: P vs ¬P
    pairs.append((p, not_p, 0.0))
    pairs.append((q, not_q, 0.0))

    # Affirming the Consequent Fallacy: P → Q vs Q → P
    pairs.append((LIRNode.implies(p, q), LIRNode.implies(q, p), 0.0))

    # Denying the Antecedent Fallacy: P → Q vs ¬P → ¬Q
    pairs.append((LIRNode.implies(p, q), LIRNode.implies(not_p, not_q), 0.0))

    # Conjunction vs Disjunction: P ∧ Q vs P ∨ Q
    pairs.append((LIRNode.conjunct(p, q), LIRNode.disjunct(p, q), 0.0))

    # Fallacy of Negation Distribution: ¬(P ∧ Q) vs ¬P ∧ ¬Q
    pairs.append((
        LIRNode.negate(LIRNode.conjunct(p, q)),
        LIRNode.conjunct(not_p, not_q),
        0.0
    ))

    # Implication vs Conjunction: P → Q vs P ∧ ¬Q
    pairs.append((LIRNode.implies(p, q), LIRNode.conjunct(p, not_q), 0.0))

    # Random variable mismatch: P vs Q
    pairs.append((p, q, 0.0))
    # Random variables: P ∧ Q vs Q ∧ R
    pairs.append((LIRNode.conjunct(p, q), LIRNode.conjunct(q, r), 0.0))

    return pairs

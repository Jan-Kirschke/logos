"""Logos LNN — Liquid Neural Network consistency classifier.

Role (per plan §2.5): given a (premise, KG-context) pair, classify
whether the premise is structurally consistent with the KG. The LNN
NEVER overrides Clingo -- it provides a parallel signal that flags
premises whose structure is musterfremd.

V1 scope (this directory): pipeline validation only. With ~30 entities
in the KG we cannot expect generalization. The success criterion is
that the pipeline produces sensible training data and the LTC model
can fit (overfit) the training set, proving the wiring is correct.
"""

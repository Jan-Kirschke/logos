"""Logos orchestrator -- the self-checking loop.

Chains M1 (parse) -> grounder -> Clingo (symbolic inference) -> LNN
(consistency check) -> reconciler -> structured Answer.

V1 focus: query path (NL question -> yes/no with audit trail). Premise
ingestion (update-the-KG) is a separate workflow and is deferred to V2.
"""

"""Logos M1 -- semantic parser.

NL -> defeasible-aware IR (intermediate representation).

V1 frontend: template/regex-based recognizer for a small grammar of
premise forms (definitions, defaults, facts). Production-grade
M1 will swap the frontend for a fine-tuned LLM with constrained
decoding. The IR contract (m1/ir.py) and the grounding interface
(m1/grounder.py) are designed to remain stable across that swap.
"""

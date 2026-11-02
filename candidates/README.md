# Knowledge candidates

The autonomous Scholar growth loop stages one auditable YAML file per normalized
claim in this directory. A candidate records direct publication links, short
evidence excerpts, source trust scores, and its promotion status.

Only fact candidates that pass the deterministic policy in
`orchestrator.knowledge_growth.PromotionPolicy` are written to the canonical
knowledge graph. Concepts, properties, and rules remain `needs_review`.

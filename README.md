# Logos

Neuro-symbolic NLU system: natural language is parsed into formal logic,
validated against a curated knowledge graph, and inferred over by a
defeasible reasoner. A Liquid Neural Network sits beside the symbolic
inference engine and flags premises that are structurally inconsistent
with the knowledge graph.

The full architecture is documented in the plan file at
`~/.claude/plans/rolle-du-bist-ein-distributed-dawn.md`.

## Status

| Module | Status |
| --- | --- |
| **Spike 0** — Defeasible-logic validation (Clingo only) | done; see `spike/` |
| **M3 V1 core** — YAML source -> ASP + KuzuDB materializer | done; see `m3/`, run `python -m m3.verify` |
| **M3 V1 vectors** — LanceDB embedding layer (BGE-small via FastEmbed) | done; grounding queries verified |
| **M3 V1 MCP** — Agent-facing MCP server | not started |
| **LNN V1** — Random-walk pipeline + consistency classifier | not started |
| **M1 V1** — Semantic parser (NL -> defeasible IR) | not started |
| **Self-checking loop V1** — Orchestrator + Pinguin test end-to-end | not started |
| **Hybrid V1** — LNN-Clingo reconciler | not started |

## Layout

```
logos/
  ontology/     Concept hierarchy, properties (YAML, agent-readable)
  facts/        Concrete entities (YAML)
  rules/        Defeasible rules (YAML)
  m3/           Loader, materializers (ASP + KuzuDB), verification
  spike/        Foundational defeasible-logic validation (done)
  build/        Materialized runtime artifacts (gitignored, regenerable)
```

## Build & verify

```
pip install -r requirements.txt
python -m m3.build                 # YAML -> build/program.lp + build/kg.kuzu + build/kg.lance
python -m m3.build --skip-vectors  # same, but skip embedding step (faster iteration)
python -m m3.verify                # rebuild + spike invariants + KuzuDB + LanceDB checks
```

First run of `m3.build` downloads the BGE-small ONNX model (~130MB) from
HuggingFace into a fastembed cache; later runs reuse it.

## Decisions locked in

- **Logic:** defeasible / non-monotonic, via ASP (Clingo)
- **KG storage:** JSON-LD + YAML source files in git, materialized to
  KuzuDB (graph) + LanceDB (vectors) at build time
- **M2 core:** Clingo (primary inference) + Liquid NN (consistency
  classifier, never overrides Clingo)
- **Agent interface:** MCP server so LLM agents can read/query the KG
  directly
- **Target scale:** 10k - 1M facts, domain-specific expert system
  (not web-scale)

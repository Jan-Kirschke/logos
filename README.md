# Logos

Neuro-symbolic NLU system: natural language is parsed into formal logic,
validated against a curated knowledge graph, and inferred over by a
defeasible reasoner. A Liquid Neural Network sits beside the symbolic
inference engine and flags premises that are structurally inconsistent
with the knowledge graph.

**Where to look:**
- **[DOCS.md](DOCS.md)** -- methodology, per-module function reference,
  development guide, glossary. Start here when you want to *modify* code.
- This README -- setup + status + a quick tour. Start here on a fresh clone.
- `~/.claude/plans/rolle-du-bist-ein-distributed-dawn.md` -- the full
  architectural plan with design-decision rationale and pushback notes.

## Status

| Module | Status |
| --- | --- |
| **Spike 0** — Defeasible-logic validation (Clingo only) | done; see `spike/` |
| **M3 V1 core** — YAML source -> ASP + KuzuDB materializer | done; see `m3/`, run `python -m m3.verify` |
| **M3 V1 vectors** — LanceDB embedding layer (BGE-small via FastEmbed) | done; grounding queries verified |
| **M3 V1 MCP** — Agent-facing MCP server (6 tools, FastMCP stdio) | done; smoke-tested, in-process + stdio client both work |
| **LNN V1** — Random-walk pipeline + LTC consistency classifier | done; overfit smoke-test passes (60 samples, 100% train acc) |
| **M1 V1** — Semantic parser (NL -> defeasible IR), template-based + grounder | done; 9/9 smoke tests pass for the supported grammar |
| **Self-checking loop V1** — Orchestrator chains M1 -> ground -> Clingo -> LNN -> Answer | done; 8/8 end-to-end Pinguin tests pass |
| **Hybrid V1** — LNN-Clingo reconciler with agree/disagree/uncertain flags | done (built into orchestrator) |

## Layout

```
logos/
  ontology/     Concept hierarchy, properties (YAML, agent-readable)
  facts/        Concrete entities (YAML)
  rules/        Defeasible rules (YAML)
  m1/           Semantic parser: IR schema, grounder, template parser
  m3/           Loader, materializers (ASP + KuzuDB + LanceDB), MCP server
  lnn/          Random walks, sample gen, LTC classifier, training, inference
  orchestrator/ Self-checking loop: NL question -> Answer + audit trace
  spike/        Foundational defeasible-logic validation (done)
  build/        Materialized runtime artifacts (gitignored, regenerable)
```

## Setup

The project uses [uv](https://docs.astral.sh/uv/) for dependency
management. Lockfile (`uv.lock`) is committed for reproducible installs.

```
uv sync --all-extras    # full install: M3 + M1 + LNN + dev tools
uv sync                 # core install: M3 + M1 + orchestrator in
                        # symbolic-only mode (skips torch + ncps)
```

Optional groups:
  - `lnn`: torch + ncps (~2GB; required for the LNN consistency check
    and training; the orchestrator gracefully degrades without it)
  - `dev`: pytest + ruff
  - `m4`: reserved for the second-brain layer (currently empty)

Run any command in the uv-managed virtualenv via `uv run`:

```
uv run python -m m3.build                 # YAML -> build/program.lp + build/kg.kuzu + build/kg.lance
uv run python -m m3.build --skip-vectors  # same, skip embedding step (faster iteration)
uv run python -m m3.verify                # rebuild + spike invariants + KuzuDB + LanceDB checks
```

First run of `m3.build` downloads the BGE-small ONNX model (~130MB) from
HuggingFace into a fastembed cache; later runs reuse it.

## Agent integration (MCP server)

After building, you can expose the KG to AI agents via the MCP server:

```
uv run python -m m3.mcp_server         # speaks stdio
uv run python -m m3.smoketest_tools    # validate the tool implementations
```

Six tools are exposed:

| Tool | Purpose |
| --- | --- |
| `search_kg` | Semantic search via LanceDB; the grounding entry point |
| `get_node` | Full structured detail for any node by id |
| `list_concepts` | Concept hierarchy (parent -> children, root list) |
| `list_rules` | All defeasible rules + known exceptions |
| `query` | Run Clingo inference; e.g. `query("can_fly", "pingu")` returns `holds=false` with a natural-language reason |
| `query_cypher` | Read-only Cypher pass-through against the KuzuDB graph (writes blocked) |

### Registering with Claude Code

Add to your `.claude/.mcp.json` (project) or `~/.claude/.mcp.json` (global):

```json
{
  "mcpServers": {
    "logos-kg": {
      "command": "python",
      "args": ["-m", "m3.mcp_server"],
      "cwd": "/absolute/path/to/logos"
    }
  }
}
```

After restart, the agent can call `logos-kg.search_kg`, `logos-kg.query`,
etc. directly. A sample config lives at `.mcp.json.example`.

## LNN consistency classifier (V1)

The LTC-based classifier predicts whether a (entity, predicate) pair is
consistent with the KG's structure. Per the architecture plan, it's a
parallel signal -- it *never* overrides Clingo, only flags premises that
look musterfremd.

```
uv run python -m lnn.samples       # see what training samples are generated
uv run python -m lnn.smoketest     # build (if needed) + train + overfit check
```

V1 caveats:
  - With ~30 entities and ~60 samples, the model overfits cleanly but
    does not generalize. That's the V1 success criterion (pipeline
    validation, not accuracy).
  - Held-out and OOD evaluation arrives once the KG is large enough
    that we can carve out structurally distinct sub-domains.
  - Training is CPU-only and takes < 1 minute for 200 epochs.

## Semantic parser (M1 V1)

NL premise -> defeasible-aware IR. V1 frontend is template/regex-based;
production M1 will fine-tune an LLM with constrained decoding. The IR
contract (`m1/ir.py`) and grounder (`m1/grounder.py`) are designed to
remain stable across that swap.

```
uv run python -m m1.smoketest   # 9 test cases covering defeasible, strict,
                         # facts, properties, ungrounded, unrecognized
```

Supported grammar:

| Pattern | IR form | Example |
| --- | --- | --- |
| `All X are Y` (concept->concept) | `strict_universal` | `All penguins are birds` |
| `All X <verb> Y` | `strict_universal` if hinted else `defeasible_universal` | `All sparrows can fly` |
| `X <verb> Y` (generic plural) | `defeasible_universal` | `Birds can fly` |
| `<Name> is a X` | `instance_fact` (existing or new entity) | `Tweety is a sparrow` |
| `<Name> has/lacks Y` | `property_fact` | `pingu has swims` |
| Out of grammar | `unrecognized` with hint | `If it rains the street is wet` |

Anything that cannot be grounded surfaces as `UngroundedPremise` with
the top-k embedding candidates, so the calling orchestrator can
disambiguate or escalate to a human.

## Self-checking loop (orchestrator)

End-to-end pipeline: a natural-language yes/no question is parsed,
grounded, evaluated by Clingo, double-checked by the LNN, then
reconciled into a single `Answer` with a structured `Trace`.

```
uv run python -m orchestrator.smoketest   # Pinguin test (EN+DE), 8 cases
```

```python
from orchestrator.pipeline import ask
a = ask("Can pingu fly?")
print(a.verdict.human_answer)
# No. (can_fly(pingu)) pingu is a bird so the default rule 'birds_fly'
# would normally apply, but pingu is a known exception (ab_fly).
# LNN agrees with the symbolic verdict (strong signal; P(consistent)=0.000, sigma=0.000).
```

Reconciler flags surfaced in `Answer.verdict.flag`:

| Flag | Meaning |
| --- | --- |
| `agreement` | Clingo and LNN concur (the normal case in-distribution) |
| `disagreement` | Symbolic verdict stands but premise looks structurally suspect; review |
| `uncertain` | LNN uncertainty too high to corroborate |
| `ungrounded` | Question / entity / predicate could not be grounded to KG ids |

The full `Trace` (one event per pipeline step) is the audit trail that
makes this system distinguishable from an LLM hallucination -- every
verdict can be replayed and justified.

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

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
| **M3 V1.5** — Source Trust Score (STS) + assertion versioning | done; `python -m m3.smoketest_milestone1` |
| **LNN V1** — Random-walk pipeline + LTC consistency classifier | done; overfit smoke-test passes (60 samples, 100% train acc) |
| **M1 V1** — Semantic parser (NL -> defeasible IR), template-based + grounder | done; 9/9 smoke tests pass for the supported grammar |
| **M1 V1.5** — LLM-based NLU->LIR parser (Gemini AI Studio or OpenAI + fallback) | done; `python -m lnn.smoketest_parser` |
| **Self-checking loop V1** — Orchestrator chains M1 -> ground -> Clingo -> LNN -> Answer | done; 8/8 end-to-end Pinguin tests pass |
| **Hybrid V1** — LNN-Clingo reconciler with agree/disagree/uncertain flags | done (built into orchestrator) |
| **Investigative Agent V2** — Serper Scholar search + GPT-4o-mini analysis + STS verification | done; `python -m orchestrator.smoketest_v2` |
| **Scholar Crawler V3** — Autonomous bootstrapping via literature crawl | done; `python -m orchestrator.smoketest_v3` |
| **Curiosity Loop** — Autonomous scouting via LNN uncertainty + investigation | done; `python -m orchestrator.curiosity_loop` |

## Layout

```
logos/
  ontology/     Concept hierarchy, properties, sources (YAML, agent-readable)
  facts/        Concrete entities + assertions (YAML)
  rules/        Defeasible rules (YAML)
  m1/           Semantic parser: IR schema, grounder, template parser
  m3/           Loader, materializers (ASP + KuzuDB + LanceDB), MCP server, bootstrapper
  lnn/          Random walks, sample gen, LTC classifier, training, inference, LIR parser
  orchestrator/ Self-checking loop: NL question -> Answer + audit trace, agents, crawler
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

First run of `m3.build` downloads the BGE-small ONNX model (~130MB) from
HuggingFace into a fastembed cache; later runs reuse it.

## Required environment variables

| Variable | Used By | Purpose |
| --- | --- | --- |
| `SERPER_API_KEY` | InvestigativeAgent, ScholarCrawler | Google Scholar search via Serper API |
| `GEMINI_API_KEY` | LIR Parser / Dashboard traces | Google AI Studio; preferred when set |
| `GEMINI_MODEL` | LIR Parser / Dashboard traces | Gemini model ID; default `gemini-3.8-flash` |
| `OPENAI_API_KEY` | OntologyBootstrapper, InvestigativeAgent, LIR Parser fallback | GPT-4o-mini for extraction & analysis |

When `GEMINI_API_KEY` is set, the LIR Parser uses Google's OpenAI-compatible
AI Studio endpoint; otherwise it uses `OPENAI_API_KEY` if present. Without
LLM keys, parsing falls back locally to deterministic heuristics. For Dashboard
traces in PowerShell:

```powershell
$env:GEMINI_API_KEY = "<Google AI Studio API key>"
$env:GEMINI_MODEL = "gemini-3.8-flash"
uv run python -m dashboard.build --no-lnn
```

The key stays in the shell environment, not in the repository. `--no-lnn`
disables only LNN training; Dashboard trace parsing still uses the configured LLM.

## All commands

### KG build & verify

```
uv run python -m m3.build                   # YAML -> build/program.lp + build/kg.kuzu + build/kg.lance
uv run python -m m3.build --skip-vectors    # same, skip embedding step (faster iteration)
uv run python -m m3.verify                  # rebuild + spike invariants + KuzuDB + LanceDB checks
uv run python -m m3.smoketest_milestone1    # test STS calculation + versioning + assertion weights
```

### MCP server (AI agent integration)

```
uv run python -m m3.mcp_server              # MCP stdio server (6 tools)
uv run python -m m3.smoketest_tools         # validate tool implementations
```

See [Agent integration (MCP server)](#agent-integration-mcp-server) for
configuration and the full tool reference.

### Semantic parser (M1)

```
uv run python -m m1.smoketest               # 10 test cases: universals, facts, ungrounded
```

### LNN consistency classifier

```
uv run python -m lnn.samples                # inspect generated training samples
uv run python -m lnn.smoketest              # build + train + overfit check (loss < 0.5, acc >= 0.9)
uv run python -m lnn.smoketest_parser       # test LLM-based NLU -> LIR parser
uv run python -m lnn.train_siamese          # train Siamese logic embedding space
```

### Orchestrator & question answering

```
uv run python -m orchestrator.smoketest         # 8 E2E tests (Pinguin EN+DE, Tweety, Perry, Rex, ...)
uv run python -m orchestrator.smoketest_v2      # InvestigativeAgent + Clingo weak constraints (Milestones 1-4)
uv run python -m orchestrator.smoketest_v3      # ScholarCrawler bootstrapping (V3)
uv run python -m orchestrator.curiosity_loop     # Autonomous scouting: scan for uncertain facts, investigate, rebuild
```

### Quick test

```
uv run python test.py                        # manual test of 3 claims (earth flat, bats echolocation, blue whales)
```

### Spike (defeasible logic prototype)

```
uv run python spike/run_spike.py             # Clingo-only: 11 tests + non-monotonicity demo
```

## Quick start: ask a question

```python
from orchestrator.pipeline import ask

a = ask("Can pingu fly?")
print(a.verdict.human_answer)
# No. (can_fly(pingu)) pingu is a bird so the default rule 'birds_fly'
# would normally apply, but pingu is a known exception (ab_fly).
# LNN agrees with the symbolic verdict (strong signal; P(consistent)=0.000, sigma=0.000).
```

The full `Answer` object carries a structured `Trace` -- one event per
pipeline step -- making every verdict replayable and auditable.

## Pipeline overview

```
   NL question
       ↓
  ┌──────────────┐
  │  LIR Parser  │  parse_to_lir() — Gemini / OpenAI or heuristic fallback
  └──────┬───────┘
         ↓ LIR AST
  ┌──────────────┐
  │   Grounder   │  symbol → KG node-id (lexicon + LanceDB embedding search)
  └──────┬───────┘
         ↓ symbol_ids
  ┌──────────────┐
  │   Clingo     │  defeasible ASP inference → holds(bool) + reason
  └──────┬───────┘
         ↓ verdict
  ┌──────────────┐
  │   LNN        │  MC-Dropout consistency check → P(consistent), σ
  └──────┬───────┘
         ↓ two signals
  ┌──────────────────┐
  │   Reconciler     │  flag: agreement / disagreement / uncertain / ungrounded
  └──────┬───────────┘
         ↓
  ┌──────────────────────────────────────────────────┐
  │   Investigative Agent (triggered on disagreement) │
  │   → Serper Scholar search + GPT-4o-mini analysis  │
  │   → STS calculation → YAML update → rebuild+retrain│
  └──────────────────────────────────────────────────┘
         ↓
   Answer + Trace
```

## Self-checking loop (orchestrator)

A natural-language yes/no question is parsed, grounded, evaluated by
Clingo, double-checked by the LNN, then reconciled into an `Answer`
with a structured `Trace`.

Reconciler flags:

| Flag | Meaning |
| --- | --- |
| `agreement` | Clingo and LNN concur (the normal case in-distribution) |
| `disagreement` | Symbolic verdict stands but premise looks structurally suspect; triggers InvestigativeAgent |
| `uncertain` | LNN uncertainty too high to corroborate |
| `ungrounded` | Question / entity / predicate could not be grounded to KG ids |

### Investigative Agent (V2)

When the reconciler detects `disagreement` or high uncertainty, the
**InvestigativeAgent** is triggered to self-correct:

1. **Serper Google Scholar search** for the entity + predicate
2. **GPT-4o-mini analysis** of search results (extracts confirmation,
   paper metadata, quote)
3. **Source Trust Score (STS)** calculation
4. If STS >= threshold (default 0.75): writes the finding as a new
   source + assertion to the YAML files
5. **Auto-rebuild & retrain**: clears all caches, re-materializes KG,
   retrains LNN
6. **Recomputes the answer** against the updated KG

```
uv run python -m orchestrator.smoketest_v2   # validates self-correction for "dracula flight_ability"
```

### Scholar Crawler (V3)

The **ScholarCrawler** bootstraps new ontology from scientific literature:

1. `crawl_and_bootstrap(topic)` — searches Serper Scholar for the topic
2. Concatenates article snippets into a text corpus
3. **OntologyBootstrapper.bootstrap_from_text(text)** — GPT-4o-mini
   extracts: concepts, properties, rules, entities, assertions
4. Integrates discoveries into YAML files (with evolution log at
   `build/ontology_evolution.log`)
5. Auto-rebuild & retrain

```
uv run python -m orchestrator.smoketest_v3  # validates bootstrapping "rattlesnake infrared_sensing"
```

### Safe autonomous Scholar growth

`orchestrator.knowledge_growth` is the guarded successor to direct crawler
writes. Scholar is used for discovery; every candidate stores direct links to
the underlying publications and short evidence excerpts under `candidates/`.
Only facts can be promoted automatically. Concepts, properties, and rules stay
in `needs_review`.

Automatic promotion requires two independent publications, at least one
peer-reviewed source, `STS >= 0.75`, combined confidence `>= 0.85`, and no
unresolved conflict. Defaults and domain mode live in `growth.yaml`.

```text
# Inspect real results without writing candidates or KG facts
uv run python -m orchestrator.knowledge_growth --topic "honey bee powered flight" --domain biology --dry-run

# Persist candidates and promote facts that clear every gate
uv run python -m orchestrator.knowledge_growth --topic "honey bee powered flight" --domain biology

# Allow research outside the configured domain allow-list
uv run python -m orchestrator.knowledge_growth --topic "quantum error correction" --domain physics --mode open --dry-run
```

The command is a bounded one-shot job suitable for Task Scheduler or cron. It
defaults to 10 queries, 20 inspected papers, and 5 promotions per run. Run the
opt-in, mutation-free live integration test with
`RUN_LIVE_SCHOLAR=1 uv run pytest -q orchestrator/test_live_scholar.py`.

### Curiosity Loop

Autonomous exploration: scans all (entity, predicate) pairs in the KG,
identifies the top-3 most uncertain via LNN MC-Dropout, investigates
the #1 gap using the InvestigativeAgent, then rebuilds and retrains.

```
uv run python -m orchestrator.curiosity_loop
```

## Semantic parser (M1 V1)

NL premise -> defeasible-aware IR. V1 frontend is template/regex-based;
production M1 will fine-tune an LLM with constrained decoding. The IR
contract (`m1/ir.py`) and grounder (`m1/grounder.py`) are designed to
remain stable across that swap.

```
uv run python -m m1.smoketest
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

## LNN consistency classifier (V1)

The LTC-based classifier predicts whether a (entity, predicate) pair is
consistent with the KG's structure. It *never* overrides Clingo, only
flags premises that look structurally suspicious.

```
uv run python -m lnn.samples       # see what training samples are generated
uv run python -m lnn.smoketest     # build (if needed) + train + overfit check
```

V1 caveats:
  - With ~30 entities and ~60 samples, the model overfits cleanly but
    does not generalize. That's the V1 success criterion (pipeline
    validation, not accuracy).
  - Training is CPU-only and takes < 1 minute for 200 epochs.

## Agent integration (MCP server)

After building, expose the KG to AI agents via the MCP server:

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

## Decisions locked in

- **Logic:** defeasible / non-monotonic, via ASP (Clingo)
- **KG storage:** JSON-LD + YAML source files in git, materialized to
  KuzuDB (graph) + LanceDB (vectors) at build time
- **M2 core:** Clingo (primary inference) + Liquid NN (consistency
  classifier, never overrides Clingo)
- **Agent interface:** MCP server so LLM agents can read/query the KG
  directly
- **Self-correction:** InvestigativeAgent + ScholarCrawler + CuriosityLoop
  bootstrap and verify facts autonomously
- **Target scale:** 10k - 1M facts, domain-specific expert system
  (not web-scale)

## Evidence-aware growth (Offline-Pilot)

Der Wachstumszyklus schreibt nicht direkt in den aktiven KG: `GrowthService` legt Kandidaten ab, prüft Quellen und veröffentlicht einen vollständigen YAML/ASP/Kuzu/Lance-Stand über Staging und den lokalen Publisher. `truth_status` unterscheidet `confirmed`, `refuted`, `unknown` und `conflicted`; `holds` ist bei Nichtwissen und Konflikt `null`.

```bash
uv run python -m orchestrator.knowledge_growth --help
uv run python -m m3.wikidata --seed-dir datasets/biology/wikidata-seed --project-root .
uv run python -m m3.wikidata --seed-dir datasets/biology/wikidata-seed --project-root . --approve
uv run python -m m3.migration --project-root .
uv run python -m m3.migration --project-root . --apply --confirm
uv run python -m m3.publisher --project-root . --recover
uv run python -m orchestrator.pilot
```

Seed-Import und Migration sind standardmäßig Vorschauen; Live-Abruf ist opt-in. Publikations-Snippets dienen nur der Entdeckung. Der Biologie-Pilot ist offline reproduzierbar, aber kein Generalisierungs- oder wissenschaftlicher Wahrheitsnachweis.

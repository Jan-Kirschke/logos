<div align="center">

# Logos

### Evidence-aware neuro-symbolic reasoning

**Logos combines defeasible logic, a versioned knowledge graph and an optional Liquid Neural Network to answer questions with explicit evidence, uncertainty and audit trails.**

[![Python](https://img.shields.io/badge/python-%3E%3D3.11-3776ab?style=flat-square)](https://www.python.org/)
[![Package manager](https://img.shields.io/badge/managed%20with-uv-6f42c1?style=flat-square)](https://docs.astral.sh/uv/)
[![Symbolic engine](https://img.shields.io/badge/logic-Clingo-0ea5e9?style=flat-square)](https://potassco.org/clingo/)
[![Agent interface](https://img.shields.io/badge/agents-MCP-22c55e?style=flat-square)](https://modelcontextprotocol.io/)
[![Prototype status](https://img.shields.io/badge/status-research%20prototype-f59e0b?style=flat-square)](#status)

[Quickstart](#quickstart) · [Why Logos?](#why-logos) · [Architecture](#architecture) · [Commands](#commands) · [Development](#development)

</div>

---

## What is Logos?

Large language models are good at language, but they are not reliable sources of truth. Logos takes a different approach:

1. **Parse** a question into a typed intermediate representation.
2. **Ground** words such as `pingu` or `can fly` to concrete graph identities.
3. **Reason** with defeasible rules and explicit exceptions.
4. **Check** provenance, time, conditions and conflicts.
5. **Answer** with a structured verdict and a replayable trace.

A canonical example is the penguin problem:

> Birds typically fly. Pingu is a bird. Pingu is an exception to the flight rule.

A classical closed-world system may produce a misleading negative answer. Logos keeps the distinction visible: defaults can be blocked, missing evidence is not negation, and conflicts are not hidden by a score.

## Why Logos?

| Capability | What it means |
| --- | --- |
| **Defeasible logic** | Defaults such as `birds typically fly` can have explicit exceptions. |
| **Open-world answers** | `unknown` is different from `refuted`; `conflicted` is different from both. |
| **Evidence-aware growth** | New claims are staged, compared with existing knowledge, reviewed and published as a batch. |
| **Versioned provenance** | Assertions, source versions, passages, revisions and derivations remain addressable. |
| **Graph-grounded NLU** | Lexical and vector candidates are disambiguated with typed graph context. |
| **Optional LNN signal** | The Liquid Neural Network flags structural surprise; it never overrides symbolic inference. |
| **Offline-first pilot** | Wikidata and publication fixtures can be replayed without network access. |
| **MCP support** | AI agents can search and query the graph through read-focused tools. |

### Truth states

Every structured query can expose one of these states:

| State | Meaning | `holds` |
| --- | --- | --- |
| `confirmed` | Positive support exists. | `true` |
| `refuted` | Explicit negative support exists. | `false` |
| `unknown` | No safe positive or negative support exists. | `null` |
| `conflicted` | Positive and negative support remain unresolved. | `null` |
| `ungrounded` | The question or identity could not be resolved. | separate parse/grounding result |

## Status

Logos is a **research prototype**, not a production knowledge service. The current repository includes:

- a working symbolic pipeline from natural language to Clingo inference;
- typed and versioned assertions with provenance and time-aware queries;
- graph-constrained grounding with biology and materials benchmarks;
- staged publication with locks, journals, backups and recovery;
- an offline Wikidata seed and publication pilot;
- an optional LNN consistency signal with safe handling of missing labels/classes;
- a complete offline test suite and OpenSpec implementation plan.

The live publication gate is intentionally opt-in. Offline pilot success is not a claim of scientific truth or broad-domain generalization.

## Quickstart

### Requirements

- Python **3.11+**
- [uv](https://docs.astral.sh/uv/)
- Optional: PyTorch and `ncps` for the LNN extra

### Install

```bash
git clone https://github.com/Jan-Kirschke/logos.git
cd logos
uv sync --extra dev
```

Install the optional LNN stack when needed:

```bash
uv sync --extra dev --extra lnn
```

### Build the local indexes

The YAML files are the source of truth. The build creates an ASP program, a KuzuDB graph index and a LanceDB vector index in a separate staged directory before publishing the runtime state.

```bash
uv run python -m m3.build
uv run python -m m3.verify
```

The first vector build may download the BGE-small ONNX model. For symbolic-only iteration:

```bash
uv run python -m m3.build --skip-vectors
```

### Ask a question

```python
from orchestrator.pipeline import ask

answer = ask("Can pingu fly?", run_lnn=False)

print(answer.verdict.truth_status)
print(answer.verdict.human_answer)
print(answer.trace.model_dump_json(indent=2))
```

The returned `Answer` contains a structured `Verdict` and a step-by-step `Trace` for parsing, grounding, symbolic inference, reconciliation and optional investigation.

## Architecture

```mermaid
flowchart LR
    A[Question] --> B[M1 Parser]
    B --> C[Graph Grounder]
    C --> D[M3 Knowledge Graph]
    D --> E[Clingo / ASP]
    D --> F[LNN signal]
    E --> G[Reconciler]
    F --> G
    G --> H[Answer + Trace]

    I[Scholar / local document] --> J[Candidate staging]
    J --> K[Evidence + policy gates]
    K --> L[Staged YAML + indexes]
    L --> M[Publisher]
    M --> D
```

### Repository map

```text
logos/
├── ontology/       shared concepts, properties and sources
├── facts/          legacy/core entity bundles
├── datasets/       domain bundles for biology, materials and vehicles
├── rules/          defeasible rules and exception markers
├── m1/             parser, IR, graph grounding and benchmarks
├── m3/             schema, loader, ASP/Kuzu/Lance builds, MCP and publishing
├── lnn/            samples, walks, LTC model, inference and training
├── orchestrator/   question answering, evidence growth and offline pilot
├── dashboard/      self-contained trace/taxonomy dashboard
├── benchmarks/     grounded cases and publication fixtures
└── openspec/       design contracts, tasks and archived changes
```

## Commands

### Tests and smoke checks

```bash
uv run pytest -q
uv run python -m m1.smoketest
uv run python -m m1.smoketest_domains
uv run python -m m3.smoketest_milestone1
```

### Grounding benchmarks

```bash
uv run python -m m1.grounding_benchmark \
  --project-root . \
  --dataset benchmarks/grounding/biology \
  --output-dir build/grounding_benchmark/biology

uv run python -m m1.grounding_benchmark \
  --project-root . \
  --dataset benchmarks/grounding/materials \
  --output-dir build/grounding_benchmark/materials
```

Both benchmarks are offline and compare grounding without context against graph-assisted grounding.

### Evidence-aware growth

Preview and execute bounded research explicitly. The CLI (`main()`) and `create_growth_service()` share the same `Grounder`, `build_kg_context` (`--max-context-nodes`, `--max-context-chars`), opt-in `--fetch-documents` (or `LOGOS_ENABLE_DOCUMENT_FETCH=1`), and atomic `stage_build` + `Publisher.publish(...)` promotion path:

```bash
uv run python -m orchestrator.knowledge_growth --help

# Mutation-free candidate/policy preview
uv run python -m orchestrator.knowledge_growth \
  --topic "honey bee powered flight" \
  --domain biology \
  --project-root . \
  --dry-run

# Optional allowlisted full-text fetch with bounded extraction budgets
uv run python -m orchestrator.knowledge_growth \
  --topic "honey bee powered flight" \
  --domain biology \
  --project-root . \
  --max-queries 2 \
  --max-papers 5 \
  --max-promotions 3 \
  --fetch-documents
```

Normal questions do not mutate the graph, and search snippets alone are never promoted. New entity and ontology proposals (`EntityProposal`, `OntologyProposal`) and conflicted candidates remain staged until reviewed explicitly via `DecisionBatch`:

```bash
# List staged candidates (e.g. needs_review) and pending decision batches
uv run python -m orchestrator.knowledge_growth review list \
  --project-root . \
  --status needs_review

# Validate cross-references and atomically publish an explicitly approved batch
uv run python -m orchestrator.knowledge_growth review approve \
  --project-root . \
  --batch <batch-id-or-yaml> \
  --decision ontology_change \
  --reviewer <reviewer-id> \
  --reason "<explicit review rationale>" \
  --approve
```

`review approve` accepts `--candidate-id`, `--ontology-id`, and `--assertion-id` selectors and refuses to write unless `--approve` is passed and all referenced proposals validate cleanly.

### Context Workspaces

Ein Context Workspace bündelt die begrenzte Sicht einer komplexen Frage: Prämissen, Quellenreferenzen, Gegenbelege, Zeit-/Ort-Scope und offene Lücken. Vorläufige Kandidaten und Ableitungen bleiben vom global veröffentlichten KG getrennt. Unbekannt bedeutet nicht widerlegt; Rewards ändern keine Wahrheits- oder Promotion-Gates.

Orts-Scope verwendet eine gegroundete Entity-ID und die explizite KG-Relation `located_in`. Snapshots unter `context_workspaces/` sind lokal und vom KG getrennt. Der Bericht gibt Quellen-IDs und Status aus, keine Dokumentpassagen oder Zugangsdaten:

```bash
uv run python -m orchestrator.context_workspace --help
uv run python -m orchestrator.context_workspace report <context-id> <sha256-fingerprint>
uv run python -m orchestrator.context_workspace_pilot
```

Über MCP erstellt und speichert `ask_with_context(question, known_at=None, valid_at=None, location=None)` für unterstützte EN/DE-Ja/Nein-Fragen (inklusive mehrwortiger/umlauthaltiger Entitäten wie `"Can white stork fly?"` oder `"Schwimmt Großer Tümmler?"`, sowohl für direkte KG-Properties als auch für defeasible Regeln) einen Snapshot und gibt `context_id`, `fingerprint`, Antwortstatus und eine kompakte `workspace_summary` zurück; Regelableitungen erscheinen als `derived`-Prämisse bzw. blockierte Defaults (`ab_*`) als `unknown` mit offener Lücke, ohne globale Fakten zu mutieren. Der gespeicherte Bericht lässt sich über `context_workspace_report(context_id, fingerprint)` abrufen. Bei Parse-, Grounding- oder Scope-/Query-Fehlern wird kein Snapshot gespeichert. Der projektspezifische Pi-Skill liegt unter `.pi/skills/context-workspace/SKILL.md`.

Die Analyse ist keine vollständige Kausalitäts- oder Vollständigkeitsgarantie. Sie verwendet begrenzte KG-Nachbarschaften; fehlende Fakten und unklare Gültigkeit bleiben sichtbar unbekannt.

### Wikidata seed, migration and build

Recommended sequence for world-knowledge grounding across `biology`, `materials` and `vehicles`:

1. Preview and explicitly approve frozen, checksum-verified Wikidata seeds (recorded as `type: manual`, `peer_reviewed: false`, never as academic peer-review evidence):

```bash
# Preview is the default (mutation-free)
uv run python -m m3.wikidata --seed-dir datasets/biology/wikidata-seed-world --project-root .
uv run python -m m3.wikidata --seed-dir datasets/materials/wikidata-seed --project-root .
uv run python -m m3.wikidata --seed-dir datasets/vehicles/wikidata-seed --project-root .

# Explicitly approve publication through the common publisher
uv run python -m m3.wikidata --seed-dir datasets/biology/wikidata-seed-world --project-root . --approve
uv run python -m m3.wikidata --seed-dir datasets/materials/wikidata-seed --project-root . --approve
uv run python -m m3.wikidata --seed-dir datasets/vehicles/wikidata-seed --project-root . --approve
```

2. Preview and apply the idempotent legacy-to-canonical `Assertion` migration, then rebuild and verify all runtime indexes:

```bash
# Read-only migration preview
uv run python -m m3.migration --project-root .

# Explicitly confirmed migration (a second run is a no-op)
uv run python -m m3.migration --project-root . --apply --confirm

# Materialize ASP, KuzuDB and LanceDB and run round-trip verification
uv run python -m m3.build
uv run python -m m3.verify

# Recover an interrupted publication journal if needed
uv run python -m m3.publisher --project-root . --recover
```

### Offline pilot and live gate

```bash
uv run python -m orchestrator.pilot
uv run python -m orchestrator.context_workspace_pilot
uv run python -m orchestrator.live_dry_run \
  --project-root . \
  --topic "honey bee powered flight" \
  --domain biology
```

The live dry-run performs no network access unless `--enable` is supplied. It prefers configured Open-Access/PMC sources, reports paywall/403/418 failures per document, and requires an exact passage match plus non-empty KG context before it can report `complete`. Even when enabled, it stays mutation-free and never promotes unattended facts.

### Knowledge incentives

The incentive ledger is a local research metric, not a truth oracle, currency or payment system. It can preview explainable rewards without mutating the KG:

```bash
uv run python -m orchestrator.knowledge_growth \
  --topic "honey bee powered flight" \
  --domain biology \
  --dry-run \
  --reward-preview

uv run python -m orchestrator.incentive_pilot
```

Rewards are blocked for duplicate, synthetic, unresolved or withdrawn evidence. Truth status and promotion policy always remain authoritative.

### MCP server

Start the read-focused MCP server over stdio:

```bash
uv run python -m m3.mcp_server
```

A minimal Claude Code configuration is available in [.mcp.json.example](.mcp.json.example):

```json
{
  "mcpServers": {
    "logos-kg": {
      "command": "uv",
      "args": ["run", "python", "-m", "m3.mcp_server"],
      "cwd": "/absolute/path/to/logos"
    }
  }
}
```

Available tools include `search_kg`, `get_node`, `list_concepts`, `list_rules`, `query`, `query_assertions`, `ask_with_context`, `context_workspace_report` and read-only `query_cypher`.

- `ask_with_context(question, known_at=None, valid_at=None, location=None)` answers a bounded EN/DE yes/no question (including multi-word, hyphenated, and umlauted entities like `"Can white stork fly?"` or `"Schwimmt Großer Tümmler?"`) grounded to a KG entity and either a KG property or a `DefeasibleRule`, saves a local workspace snapshot under `context_workspaces/`, and returns `ok`, `status`, `truth_status`, `holds`, `context_id`, `fingerprint` and `workspace_summary` (with rule derivations recorded as `derived` premises and blocked defaults `ab_*` kept `unknown`). Unsupported grammar forms, ambiguous grounding, pure concepts without a property or rule, or unknown/invalid scope arguments (`known_at`, `valid_at`, `location`) fail closed with `ok: false` and `clarification` / `error` without saving a snapshot.
- `context_workspace_report(context_id, fingerprint)` retrieves the stored snapshot audit report for the returned `context_id` and SHA-256 `fingerprint`.

## Configuration and optional services

| Variable | Used for |
| --- | --- |
| `OPENAI_API_KEY` | Structured claim extraction and controlled analysis |
| `LOGOS_OPENAI_MODEL` | Optional OpenAI model override for extraction |
| `SERPER_API_KEY` | Google Scholar discovery |
| `GEMINI_API_KEY` | Optional LIR parser backend |
| `GEMINI_MODEL` | Optional Gemini model override |
| `LOGOS_ENABLE_DOCUMENT_FETCH=1` | Enable document retrieval after discovery |
| `LOGOS_PUBLICATION_HOSTS` | Optional comma-separated additions to the public HTTPS allowlist |

No API key is required for the offline tests, local KG queries, frozen seed validation or publication fixtures.

## Development

The project uses [OpenSpec](https://github.com/Fission-AI/OpenSpec) artifacts under `openspec/` to keep behavior, design and implementation tasks aligned.

```bash
uv run pytest -q
openspec validate evidence-grounded-knowledge-growth --strict
```

Read [DOCS.md](DOCS.md) for module-level details, schema contracts, design decisions and operational notes. [PROJEKTBESCHREIBUNG.md](PROJEKTBESCHREIBUNG.md) contains the longer German project description.

## Limitations

- The parser still supports a deliberately bounded grammar.
- The LNN is an optional structural signal, not a truth oracle.
- The offline fixtures are small pilot datasets.
- A publication passage can be checked for identity and relevance, but no software system can guarantee scientific truth from text alone.
- Live source access and unattended promotion remain gated until the live acceptance check is explicitly enabled and passed.

## License

No license file is currently included. Treat the repository as source-available until a license is added.

# Logos — Documentation

Diese Datei beschreibt das **was, wie und warum** des gesamten Systems. Sie
ist die zentrale Anlaufstelle wenn du:
- den **Code manuell weiterentwickeln** willst und verstehen musst was wo
  warum hängt;
- ein **neues Modul / Domain / Rule** einfügen willst und die Pipeline
  von Anfang bis Ende durchlaufen brauchst;
- eine bestimmte **Methodik** (defeasible logic, LTC, MC-Dropout, etc.)
  schnell nachschlagen willst.

Die Architektur-Entscheidungen mit voller Begründung stehen im Plan-File
unter `~/.claude/plans/rolle-du-bist-ein-distributed-dawn.md` — DOCS.md
hier ist der **operative Code-Begleiter**.

---

## Inhaltsverzeichnis

1. [Methodik-Übersicht](#1-methodik-übersicht)
2. [Modul-Walkthroughs](#2-modul-walkthroughs)
   - 2.1 [Spike — Defeasible Logic mit Clingo](#21-spike--defeasible-logic-mit-clingo)
   - 2.2 [M3 — Knowledge Graph](#22-m3--knowledge-graph)
   - 2.3 [M1 — Semantischer Parser](#23-m1--semantischer-parser)
   - 2.4 [LNN — Konsistenz-Klassifikator](#24-lnn--konsistenz-klassifikator)
    - 2.5 [Orchestrator — Self-Checking Loop](#25-orchestrator--self-checking-loop)
    - 2.5.7 [LIR Parser](#257-lir-parser-lnnlir_parserpy)
    - 2.5.8 [Investigative Agent](#258-investigative-agent-orchestratoragentpy)
    - 2.5.9 [Scholar Crawler](#259-scholar-crawler-orchestratorcrawlerpy)
    - 2.5.10 [Ontology Bootstrapper](#2510-ontology-bootstrapper-m3bootstrapperpy)
    - 2.5.11 [Curiosity Loop](#2511-curiosity-loop-orchestratorcuriosity_looppy)
    - 2.5.12 [Source Trust Score](#2512-source-trust-score-m3smoketest_milestone1py)
    - 2.5.13 [Neue Agent-Commands](#2513-neue-agent-commands)
    - 2.5.15 [Context Workspace](#251515-context-workspace-orchestratorcontext_workspacepy)
3. [Entwicklungs-Guide](#3-entwicklungs-guide)
4. [Architektur-Entscheidungen (warum so?)](#4-architektur-entscheidungen-warum-so)
5. [Glossar](#5-glossar)

---

## 1. Methodik-Übersicht

### Das Problem

Natürliche Sprache logisch *verstehen* statt nur statistisch zu verarbeiten.
Die klassische Falle: aus „Alle Vögel fliegen" + „Pinguin ist ein Vogel"
folgt formal „Pinguin fliegt" — logisch korrekt, faktisch falsch. Das
System soll diese Diskrepanz **explizit machen**, nicht verbergen.

### Die Lösung: drei Säulen

| Säule | Rolle | Konkrete Wahl |
| --- | --- | --- |
| **Logik-Typ** | Defeasible (nicht-monoton) — Defaults mit explizit benannten Ausnahmen | Answer Set Programming via Clingo |
| **Wissen** | Kuratierter Domänen-KG, agent-lesbar, deterministisch reproduzierbar | YAML in git → KuzuDB + LanceDB → ASP |
| **Generalisierung** | Strukturelle Konsistenz-Prüfung für unbekannte Prämissen | Liquid Time-Constant NN als binärer Klassifikator |

### Der Datenfluss

```
   NL-Frage
      ↓
  ┌─────────┐
  │   M1    │  Parser:  NL → IR (Pydantic), Grounder: surface → KG-node-id
  └────┬────┘
       │ IR mit symbol_ids
       ↓
  ┌─────────┐
  │   M3    │  KG-Lookup, Cypher, semantische Suche
  └────┬────┘
       │ KG-Kontext
       ↓
  ┌─────────┐
  │   M2    │  Clingo: defeasible ASP-Inferenz, gibt Verdict + Beweis-Trace
  └────┬────┘
       │ holds + reason
       ↓
  ┌─────────┐
  │   LNN   │  Parallele Konsistenz-Prüfung (P(consistent), σ)
  └────┬────┘
       │ Zweit-Signal
       ↓
  ┌─────────────┐
  │ Reconciler  │  agreement / disagreement / uncertain / ungrounded
  └─────┬───────┘
        ↓
   Answer + Trace
```

**Wichtig:** Der LNN überstimmt Clingo *nie*. Er ist ein paralleler Prüfer,
der strukturell verdächtige Prämissen flaggt. Die symbolische Inferenz
bleibt die Quelle für Wahrheits-Aussagen; der LNN signalisiert nur
„passt diese Frage zum KG-Muster?".

### Der Pinguin-Test als Lackmus

Eingabe: „Can pingu fly?"
- Erwartung: **No**.
- Begründung: pingu ist ein Vogel, die Default-Regel „Vögel fliegen"
  würde greifen — aber pingu ist als `ab_fly`-Ausnahme markiert,
  also blockiert.
- LNN-Signal: niedrige P(consistent) für `can_fly(pingu)` →
  agreement mit Clingo → `flag = "agreement"`.

Wenn dieser Test durchgeht, ist der Audit-Trail funktional und unterscheidet
das System von einer LLM-Halluzination.

---

## 2. Modul-Walkthroughs

### 2.1 Spike — Defeasible Logic mit Clingo

**Ordner:** `spike/`

**Zweck:** Foundational validation. Beweist dass ASP's stable-model-Semantik
mit Negation-as-Failure das Pinguin-Problem nativ löst — *ohne* dass wir
M1, M3 oder LNN brauchen.

**Files:**

| Datei | Inhalt |
| --- | --- |
| `rules.lp` | Defeasible Defaults + Taxonomie-Lift-Regeln + Exception-Marker |
| `facts.lp` | Konkrete Tier-Entitäten (sparrow, penguin, etc.) |
| `run_spike.py` | Python-Harness: lädt ASP, ruft Clingo, validiert 11 Test-Cases plus eine Non-Monotonizität-Demo |

**Das zentrale Idiom in ASP:**
```prolog
can_fly(X) :- bird(X), not ab_fly(X).
ab_fly(X)  :- penguin(X).
```
`not ab_fly(X)` ist Negation-as-Failure — die Regel feuert *außer* der
ab-Marker ist explizit ableitbar. Das ist genau Default Logic.

**Funktionen in `run_spike.py`:**

| Funktion | Beschreibung |
| --- | --- |
| `solve(files)` | Lädt eine Liste von .lp-Dateien in eine Clingo-Control, ground+solve, gibt die Atome aus dem ersten stable model als Liste von Strings |
| `extract(predicate, atoms)` | Filtert Atome nach Prädikatsname und gibt die Argument-Sets zurück |
| `run_baseline(spike_dir)` | Führt 11 Tests gegen das `rules.lp + facts.lp`-Programm aus; jeder Test prüft ob `predicate(entity)` im stable model erscheint |
| `run_nonmonotonic_demo(spike_dir)` | Fügt zur Laufzeit `ab_fly(mystery_bird).` hinzu und prüft dass `can_fly(mystery_bird)` aus dem stable model verschwindet — das ist non-monotone Inferenz die FOL nicht leisten kann |

**Erweitern:** Neue Default-Regeln gehen in `rules.lp`; neue Tier-Klassen
in `rules.lp` (Taxonomie) + `facts.lp` (Instanzen); neue Test-Cases in
`SPIKE_INVARIANTS` in `run_spike.py`.

---

### 2.2 M3 — Knowledge Graph

**Ordner:** `m3/`, plus Source-Files in `ontology/`, `facts/`, `rules/`, plus
materialisierte Artefakte in `build/` (gitignored).

**Zweck:** Wissensspeicher. Source-of-Truth sind YAML-Dateien (versionierbar
in git, lesbar von Menschen *und* AI-Agenten). Daraus werden drei
Runtime-Indizes gebaut: ein ASP-Programm für Inferenz, ein KuzuDB-Graph
für Cypher-Queries, ein LanceDB-Vektor-Index für semantische Suche.

#### 2.2.1 Source-Dateien

```
ontology/
  concepts.yaml      Konzept-Hierarchie (animal, bird, mammal, sparrow, ...)
  properties.yaml    Properties (flight_ability, swims, lays_eggs)
facts/
  animals.yaml       Konkrete Entitäten (tweety, pingu, perry, ...)
rules/
  defeasible.yaml    Default-Regeln (birds_fly, mammals_live_birth)
```

#### 2.2.2 Schema (`m3/schema.py`)

Pydantic-Modelle, die beim Laden validieren:

| Klasse | Bedeutung |
| --- | --- |
| `Concept` | Eine Klasse in der Taxonomie. `id`, `label`, `subClassOf: list[id]` |
| `Property` | Ein Attribut, das eine Entität haben/nicht haben kann |
| `PropertyAssertion` | Vorkommen einer Property an einer Entität, mit `value`, `sources`, `confidence` |
| `Entity` | Ein konkretes Individuum mit `instanceOf`, optional `labels`, `hasProperty`, `lacksProperty`, `abnormalFor` |
| `DefeasibleRule` | Eine Default-Regel mit `antecedent_concept`, `ab_marker`, `consequent_predicate`, `strength: default\|strict` |
| `KnowledgeGraph` | Das materialisierte Top-Level-Objekt mit dicts für alle vier Klassen + `validate_references()` Methode |

ASP-sichere Identifier (lowercase, underscores, beginnt mit Buchstabe)
werden durch den Validator `_ASP_IDENT` erzwungen. `ab_marker` muss mit
`ab_` beginnen damit die Exception-Semantik im generierten Programm
sichtbar ist.

#### 2.2.3 Loader (`m3/loader.py`)

| Funktion | Beschreibung |
| --- | --- |
| `_load_yaml_list(path)` | Lädt eine YAML-Datei und erwartet eine top-level Liste; gibt rohe dicts zurück |
| `load_kg(project_root)` | Sammelt alle Source-Files unter `ontology/`, `facts/`, `rules/` und gibt einen validierten `KnowledgeGraph` zurück; fail-loudly bei Schema-Verletzungen *und* bei Cross-Reference-Brüchen (z.B. Entity, die ein nicht-existentes Concept referenziert) |

#### 2.2.4 ASP-Materializer (`m3/build_asp.py`)

| Funktion | Beschreibung |
| --- | --- |
| `materialize_asp(kg)` | Generiert das vollständige Clingo-Programm als String. Mapping: Concept.subClassOf → Lift-Regeln; DefeasibleRule → Default-Regel mit `not ab_marker`; Entity.instanceOf → ground fact; Entity.abnormalFor → ab-marker fact; PropertyAssertion → has_X / lacks_X fact. Output ist deterministisch sortiert, byte-stable bei gleichem KG-Input — diffbar in git |

#### 2.2.5 KuzuDB-Materializer (`m3/build_kuzu.py`)

| Funktion | Beschreibung |
| --- | --- |
| `materialize_kuzu(kg, db_path)` | Baut eine frische KuzuDB an `db_path`. Schema: 4 Node-Tables (Concept, Property, Entity, DefeasibleRule), 6 Rel-Tables (SubClassOf, InstanceOf, HasProperty, LacksProperty, AbnormalFor, AntecedentOf). Bestehende DB wird gelöscht und neu erzeugt — KuzuDB ist read-only nach Build |

#### 2.2.6 Embedding-Layer (`m3/embed.py`, `m3/build_lance.py`)

| Funktion | Beschreibung |
| --- | --- |
| `_render_concept(kg, cid)` | Erzeugt einen text-Beschreibungs-String für ein Concept (Label, Eltern-Klassen, Beschreibung); wird embedded und in LanceDB gespeichert |
| `_render_property(kg, pid)` | Analoges für Properties |
| `_render_entity(kg, eid)` | Analoges für Entitäten — enthält instanceOf, hasProperty/lacksProperty, abnormalFor + dessen Beschreibung |
| `_render_rule(kg, rid)` | Analoges für DefeasibleRules — wichtig damit Surface-Strings wie "can fly" zur richtigen Rule grounden |
| `render_kg(kg)` | Iteriert alle 4 Knoten-Typen sortiert und gibt `NodeText`-Objekte |
| `embed_texts(texts)` | Embed batch mit FastEmbed (BGE-small via ONNX) — 384-dim float vectors, kein torch |
| `materialize_lance(kg, db_path)` | Schreibt eine LanceDB-Tabelle `nodes` mit Spalten (node_id, node_type, text, vector) |
| `open_table(db_path)` | Öffnet die bestehende Tabelle für Query-Zugriff |

#### 2.2.7 Build-Skript (`m3/build.py`)

| Funktion | Beschreibung |
| --- | --- |
| `build(project_root, skip_vectors=False)` | End-to-end: lädt YAML, materialisiert nach ASP, KuzuDB, LanceDB. `--skip-vectors` überspringt den (relativ langsamen) Embedding-Schritt für schnelle Iteration während Schema-Änderungen |
| `main(argv)` | CLI-Entry-Point für `uv run python -m m3.build` |

#### 2.2.8 Round-Trip-Verifizierer (`m3/verify.py`)

| Funktion | Beschreibung |
| --- | --- |
| `_solve(program_path)` | Wie im Spike: Clingo-Solve, gibt predicate→set-of-entities |
| `_check_asp(program_path)` | Prüft 10 spike-Invarianten gegen das generierte Programm — muss identisch zum hand-geschriebenen Spike sein |
| `_check_kuzu(db_path)` | Drei Cypher-Sanity-Queries (transitive SubClassOf, AbnormalFor lookup, LacksProperty filter) |
| `_check_lance(db_path)` | Semantic-search Grounding-Tests: „a flightless bird" muss Pinguin-artige Knoten finden |
| `main()` | Orchestriert build + alle drei Checks; exit code 0 = alles grün |

#### 2.2.9 Agent-Tools (`m3/tools.py`, `m3/mcp_server.py`)

`m3/tools.py` enthält die Logik; `m3/mcp_server.py` ist nur ein dünner
FastMCP-Wrapper. Tools sind als reine Python-Funktionen testbar (via
`m3/smoketest_tools.py`).

| Tool | Aufgabe |
| --- | --- |
| `search_kg(query, limit, node_type)` | Semantische Suche via LanceDB; Grounding-Entry-Point |
| `get_node(node_id)` | Vollständige strukturierte Details zu einem Knoten (Concept, Entity, Property oder DefeasibleRule) |
| `list_concepts()` | Concept-Hierarchie als parent→children mapping + roots |
| `list_rules()` | Alle defeasible rules mit bekannten Ausnahmen |
| `query(predicate, entity=None)` | Defeasible-Inferenz via Clingo; entity-optional. Mit entity: holds + reason. Ohne entity: alle Entities für die predicate gilt |
| `query_assertions(subject, predicate, ...)` | Direkte kanonische Assertions-Abfrage mit optionalem Objekt, Bedingungen, `known_at` und `valid_at` |
| `ask_with_context(question, known_at=None, valid_at=None, location=None)` | Parst & groundet unterstützte EN/DE-Ja/Nein-Fragen (inkl. Mehrwort-Entitäten, KG-Properties und `DefeasibleRule`-Ableitungen mit optionalem Zeit-/Orts-Scope), speichert einen Context-Workspace-Snapshot und liefert Antwortstatus, `workspace_summary`, `context_id` und `fingerprint` (bei Parse-/Grounding-/Scope-/Query-Fehlern ohne Snapshot) |
| `context_workspace_report(context_id, fingerprint)` | Liest den gespeicherten Context-Workspace-Auditbericht anhand von `context_id` und SHA-256-`fingerprint` |
| `query_cypher(cypher)` | Read-only Cypher-Pass-through gegen KuzuDB; Writes werden geblockt |

#### 2.2.10 Domain hinzufügen

1. Neue Concepts in `ontology/concepts.yaml` (mit `subClassOf` falls Taxonomie)
2. Falls neue Properties: in `ontology/properties.yaml`
3. Neue Defeasible-Rules: in `rules/defeasible.yaml` (mit `ab_marker: ab_<predicate>`)
4. Konkrete Entitäten: neue Datei in `facts/` oder bestehende ergänzen
5. `uv run python -m m3.build` — neu materialisieren
6. `uv run python -m m3.verify` — Round-Trip prüfen

#### 2.2.11 `datasets/` — Domain-Bundles

Neue Domänen werden **nicht** in die Kern-Dateien (`ontology/`, `facts/`,
`rules/`) gemischt, sondern als in sich geschlossenes **Domain-Bundle** unter
`datasets/<domain>/` abgelegt. Der Loader (`m3/loader.py`) scannt jedes
Unterverzeichnis und typisiert die Dateien nach ihrem Namen:

```
datasets/
  vehicles/
    concepts.yaml     # -> Concept
    properties.yaml   # -> Property
    rules.yaml        # -> DefeasibleRule
    entities.yaml     # -> Entity
    sources.yaml      # -> Source
  materials/
    ...
  biology/
    ...
```

Regeln:
- Jede Datei ist wie die Kern-Dateien eine **flache Top-Level-Liste**.
- Alle fünf Typ-Dateien sind optional (eine Domain ohne eigene Sources
  lässt `sources.yaml` weg).
- **Ein Namespace pro Knotentyp** über Kern + alle Bundles hinweg — eine
  doppelte id (egal ob in `ontology/` oder einem Bundle) ist ein harter
  Fehler.
- Ein Bundle darf gegen Kern-Konzepte linken: `datasets/biology/concepts.yaml`
  hat `reptile subClassOf animal`, weil `animal` aus `ontology/concepts.yaml`
  im gemergten KG sichtbar ist.
- Unbekannte Dateinamen (z.B. `datasets/x/notes.yaml`) sind ein harter
  Fehler — kein stilles Ignorieren.

Neue Domain anlegen:
1. `datasets/<domain>/{concepts,properties,rules,entities,sources}.yaml` schreiben
   (nur die tatsächlich benötigten Dateien).
2. `uv run python -m m3.build && uv run python -m m3.verify`.
3. `uv run python -m m3.smoketest_domains` — Referenz-Integrität + ASP +
   Clingo-Invarianten über alle Domänen.

Aktuell ausgeliefert: `vehicles` (Räder-/Kraftstoff-Defaults), `materials`
(Metalle-fest / Nichtmetalle-isolieren) und `biology` (Reptilien-Oviparie /
Fisch-Kiemen / Insekten-Flug) — jeweils reale Fakten mit gemischter
Provenance (ein Teil mit `Source` + `WeightedPropertyAssertion`, der Rest
bare).

---

### 2.3 M1 — Semantischer Parser

**Ordner:** `m1/`

**Zweck:** Natürliche Sprache → strukturierte IR mit gegroundeten
Symbol-IDs. V1 ist template/regex-basiert; die Production-M1 wird ein
fine-tuned LLM mit constrained decoding. Das IR-Schema und der
Grounder bleiben stabil über diesen Swap.

#### 2.3.1 IR-Schema (`m1/ir.py`)

| Klasse | Bedeutung |
| --- | --- |
| `GroundingCandidate` | Ein Kandidat aus der Embedding-Suche: `node_id`, `node_type`, `text`, `distance` |
| `GroundedTerm` | Ein Surface-Term + sein Mapping zur KG-Node: `surface`, `symbol_id` (None wenn ungegroundet), `node_type`, `confidence`, `candidates` |
| `Predicate` | Ein Prädikat appliziert auf Argumente: `term: GroundedTerm`, `args: list[str]`, `negated: bool` |
| `StrictUniversal` | „all X are Y" — wird zu `Y(x) :- X(x).` ohne Exceptions |
| `DefeasibleUniversal` | „X typically Z" — Default-Regel mit Exception-Marker |
| `InstanceFact` | „<Name> is a X" — entity instantiation; neue Entitäten haben `symbol_id=None` |
| `PropertyFact` | „<Name> has/lacks Y" — Property-Assertion |
| `UngroundedPremise` | Struktur wurde erkannt, mindestens ein Term groundet nicht — enthält `ungrounded_terms` mit Kandidaten |
| `UnrecognizedPremise` | Kein Template hat gematcht — enthält `hint` mit unterstützten Formen |

Der `IR`-Union-Type ist der Vertrag den M2/M3 konsumieren.

#### 2.3.2 Grounder (`m1/grounder.py`)

Zwei-Stufen-Policy:
1. **Lexikon** (case-insensitive, Plural-Fallback): wenn der Surface-Term
   exakt einen KG-Label/Alias matched, sofortiges Mapping mit Confidence 1.0.
2. **Embedding-Suche** via LanceDB: falls kein Lexikon-Treffer, top-k
   Nearest-Neighbors. Confidence-Threshold + Margin-Guard (top-1 muss
   top-2 schlagen).

| Funktion | Beschreibung |
| --- | --- |
| `_try_singular(surface)` | Naive Depluralisierung („birds" → „bird") für English; returns None wenn nicht anwendbar |
| `Grounder.__init__(project_root)` | Lädt KG, öffnet LanceDB, baut Lexikon (Concept-Labels, Property-Labels, Entity-Labels, Rule-IDs und ihre Consequent-Predicate-Namen) |
| `Grounder.ground(surface, config)` | Hauptmethode: gibt einen `GroundedTerm` zurück. Config erlaubt `node_type_filter` (nur Concepts, nur Entitäten, ...) und Threshold-Anpassung |
| `default_grounder()` | LRU-cached Singleton |

#### 2.3.3 Template-Parser (`m1/parser.py`)

Sechs Patterns mit präzisem Strict-vs-Default-Heuristik:

| Pattern | Regex | IR-Form | Strict? |
| --- | --- | --- | --- |
| `All X are/can/... Y` | `RE_ALL_FULL` | universal | strikt wenn beide Concepts oder lexikalischer Hinweis ("by definition") |
| `X verb Y` (generisch) | `RE_GENERIC` | defeasible_universal | nie strikt (außer Hinweis) |
| `<Name> is a X` | `RE_INSTANCE` | `InstanceFact` | n/a |
| `<Name> has/lacks Y` | `RE_PROPERTY` | `PropertyFact` | n/a |

| Funktion | Beschreibung |
| --- | --- |
| `_normalize_plural(noun)` | Naive Depluralisierung (subject side) |
| `_verb_to_predicate_form(verb)` | Mapping „can not" → ("can", negated=True) etc. |
| `_surface_to_predicate_text(verb, tail)` | Kombiniert Verb + Tail zum grounding-tauglichen Surface („can fly", „warm-blooded", etc.) |
| `Parser.parse(text)` | Versucht jedes Template; gibt den ersten Match oder `UnrecognizedPremise` zurück |
| `Parser._build_universal(...)` | Gemeinsamer Builder für strict/defeasible universals; entscheidet strictness anhand der Heuristik |
| `parse(text)` | Convenience: nutzt den default-Grounder-Singleton |

#### 2.3.4 Smoke-Test (`m1/smoketest.py`)

9 Cases: 3× defeasible, 1× strict, 2× instance, 1× property, 1× ungrounded,
1× unrecognized. Validiert IR-Form, Subject/Predicate-Grounding, Negation.

#### 2.3.5 Neuen Pattern hinzufügen

1. Regex in `parser.py` definieren (z.B. `RE_HAS_MANY` für „Most X are Y")
2. Template-Handler-Methode auf `Parser` (z.B. `_parse_has_many`)
3. In `Parser.parse()` zur Handler-Liste hinzufügen
4. Test-Case in `smoketest.py`

---

### 2.4 LNN — Konsistenz-Klassifikator

**Ordner:** `lnn/`

**Zweck:** Paralleles Plausibilitäts-Signal zum symbolischen Verdict.
Bekommt eine (Entity, Predicate)-Anfrage und gibt zurück:
*„passt das zum strukturellen Muster im KG?"* als P(consistent) ∈ [0,1]
plus Uncertainty σ.

**Wichtig:** Der LNN entscheidet nichts. Clingo bleibt die Quelle der
Wahrheit. Der LNN flaggt nur strukturell verdächtige Prämissen.

#### 2.4.1 Walks (`lnn/walks.py`)

Deterministische BFS-artige Walks durch den KuzuDB-Graphen: vom Entity
aus zu seiner Klasse, dann zu Taxonomie-Vorfahren, Geschwister-Instanzen
derselben Klasse, Properties, Rule-Annotations. Output ist eine geordnete
Liste von `node_id`s.

| Funktion | Beschreibung |
| --- | --- |
| `walk_for_entity(conn, entity_id, config)` | Berechnet einen einzelnen Walk; Config-Knobs: `taxonomy_depth`, `include_siblings`, `sibling_cap`, `include_properties`, `include_rules`, `max_length` |
| `walks_for_entities(db_path, entity_ids, config)` | Convenience-Batch |

#### 2.4.2 Sample-Generierung (`lnn/samples.py`)

Pro Stable-Model-Atom wird ein Trainings-Sample erzeugt. Drei Klassen:
- **Positive**: echtes Atom im stable model (`can_fly(tweety)`, `live_birth(rex)`, ...)
- **Hard-Negative**: defaulted-but-blocked — Entity satisfies the rule's
  antecedent AND has the ab_marker. Das ist die wertvollste Klasse weil
  sie strukturell ähnlich zu Positives aussieht. Quelle: jedes
  `abnormalFor:[rule_id]`-Annotation.
- **Easy-Negative**: Prädikat passt überhaupt nicht (z.B. `can_fly(rex)`
  — Hund ist kein Vogel).

Ground-Truth-Orakel: Clingo. Der LNN lernt die Clingo-Outputs zu
imitieren über strukturelle Features.

| Klasse / Funktion | Beschreibung |
| --- | --- |
| `SampleKind` enum | POSITIVE / HARD_NEGATIVE / EASY_NEGATIVE |
| `Sample` dataclass | `entity`, `predicate`, `label: 0 \| 1`, `kind` |
| `_stable_model(program_path)` | Wie im Spike: dict predicate → set of entities |
| `generate_samples(project_root, rng_seed, easy_neg_multiplier)` | Erzeugt die komplette Sample-Liste — deterministisch via rng_seed |
| `summarize(samples)` | Counts pro Klasse + Labels |

#### 2.4.3 PyTorch-Dataset (`lnn/dataset.py`)

Verpackt Samples in Sequenzen für die LTC-Cell:

```
sequence = [predicate_emb, entity_emb, walk_neighbor_1_emb, ..., zero_pad]
```

Predicate-Embedding wird *on-the-fly* via FastEmbed berechnet (jede
DefeasibleRule hat eine Beschreibung). Entity- und Walk-Knoten-Embeddings
kommen aus LanceDB (geteilt mit dem Grounder).

| Klasse / Funktion | Beschreibung |
| --- | --- |
| `DatasetConfig` | `max_seq_len`, `walk_config` |
| `_predicate_descriptions(project_root)` | Maps predicate-name → text-Beschreibung der Rule |
| `ConsistencyDataset.__init__` | Precomputes walks + node embeddings + predicate embeddings (one-time pass) |
| `ConsistencyDataset.__getitem__` | Liefert `{"sequence": Tensor, "length": int-Tensor, "label": float-Tensor}` |

#### 2.4.4 Modell (`lnn/model.py`)

LTC-Cell (Liquid Time-Constant) mit NCP-Wiring (Neural Circuit Policies).
Architektur:

```
Input (B, T, 384)
  ↓
Linear projection 384 → 64 (projected_dim)
  ↓
LTC cell mit AutoNCP(units=32, output_size=16)
  ↓
Last hidden state am echten (non-padded) Endpunkt
  ↓
Dropout (bleibt an bei Inference für MC-Dropout)
  ↓
Linear head → 1 logit
```

| Klasse / Funktion | Beschreibung |
| --- | --- |
| `ModelConfig` | Hyperparameter (input_dim, projected_dim, units, output_size, dropout, mc_passes) |
| `LiquidConsistencyClassifier.forward(seq, lengths)` | Returns logits (B,). Length-Argument extrahiert den Output am letzten echten Timestep |
| `LiquidConsistencyClassifier.predict_with_uncertainty(seq, lengths)` | MC-Dropout: aktiviert Dropout im inference, läuft mc_passes Forward-Passes, gibt (mean_prob, std) zurück. std ist das Uncertainty-Maß σ |

#### 2.4.5 Training (`lnn/train.py`)

Standard PyTorch-Loop: AdamW + BCEWithLogitsLoss. Eval ist nur auf dem
Trainings-Set selbst (V1 = Overfit-Check, keine echte Generalisierung
mit ~30 Entities möglich).

| Klasse / Funktion | Beschreibung |
| --- | --- |
| `TrainConfig` | epochs, batch_size, lr, weight_decay, log_every |
| `TrainOutcome` | final_loss, final_train_accuracy, accuracy_by_kind, accuracy_by_label |
| `_accuracy_by_kind(model, dataset, samples)` | Pro-Klasse-Accuracy auf dem Trainings-Set (Overfit-Indikator) |
| `train(project_root, train_config, ...)` | Hauptloop; returns (model, dataset, samples, outcome) |
| `report(outcome)` | Pretty-print für den Smoketest |

#### 2.4.6 On-demand-Inferenz (`lnn/inference.py`)

Für den Orchestrator: einzelne (entity, predicate)-Anfragen ohne
DataLoader-Overhead. Reuses dieselbe Sequenz-Logik wie das Dataset.

| Funktion | Beschreibung |
| --- | --- |
| `_kg_data(project_root)` | LRU-cached: lädt den KG |
| `_kuzu_conn(project_root)` | LRU-cached: read-only KuzuDB connection |
| `_node_embeddings(project_root)` | LRU-cached: dict node_id → ndarray |
| `_embed_predicate(project_root, name)` | LRU-cached pro predicate: text-Beschreibung embedded |
| `build_sequence_for(...)` | Baut das (1, T, D)-Tensor + length für die LTC-Cell |
| `predict(project_root, model, entity_id, predicate_name, config)` | Returns (mean_prob, sigma) als floats |

#### 2.4.7 Smoke-Test (`lnn/smoketest.py`)

Buildet wenn nötig, trainiert auf den ~60 Samples, prüft dass die Hard-
Negative-Accuracy und die Positive-Accuracy ≥ 0.9 sind (Overfit-Schwelle).
Zeigt MC-Dropout-Outputs auf einer Handvoll Samples zur Demonstration.

#### 2.4.8 LNN nach KG-Änderungen neu trainieren

Das LNN ist auf den materialisierten KG trainiert. Nach jeder substantiellen
KG-Änderung (mehr Entitäten, neue Rules, neue ab-Marker):
1. `uv run python -m m3.build` — KG neu materialisieren
2. `uv run python -m lnn.smoketest` — re-trainiert + validiert; persistiert
   das Modell aktuell nicht (Lazy-train pro Prozess via lru_cache)

Für echte Persistenz: `torch.save(model.state_dict(), path)` in train.py
hinzufügen + analoges Load in inference.py.

---

### 2.5 Orchestrator — Self-Checking Loop

**Ordner:** `orchestrator/`

**Zweck:** End-to-end-Pipeline. Nimmt eine NL-Frage, koordiniert alle
anderen Module, gibt eine strukturierte Antwort mit Audit-Trace.

#### 2.5.1 Frage-Parser (`orchestrator/question.py`)

Subset des M1-Parsers, spezialisiert auf kompakte EN/DE-Ja/Nein-Fragen. Unterstützt mehrwortige, bindestrich- und umlauthaltige Entitätsnamen (`White Stork`, `VW Golf`, `Großer Tümmler`, `Weißer Hai`, `Airbus A320`) sowie zusammengesetzte Prädikatsphrasen (`_MULTI_WORD_PREDICATES`, längste zuerst):

- `Can X Y?` → surface `"can Y"` bzw. normalisiertes Prädikat (`swims`, `flight_ability`, `can fly`, …)
- `Kann X Y?` (Deutsch) → mit `_DE_TO_EN_VERBS`-Mapping (`fliegen`, `schwimmen`, `atmen`, `brennen`, `verbrennen`, `isolieren`, `legen`, `leiten`), surface `"can <verb_en>"` bzw. kanonisch (z. B. `swim` → `swims`)
- `Does/Do X Y?` und `Does/Do X have Y?` → surface `"Y"` (inkl. Mehrwort-Prädikate wie `burns_fuel`, `has_wheels`, `lays_eggs`)
- `Has/Have X Y?` und `Hat/Haben X Y?` → surface `"Y"` (mit DE→EN-Mapping)
- `Is X a/an Y?`, `Ist X ein/eine/... Y?` sowie `Is/Ist X Y?` → surface `"Y"` (mit `_DE_TO_EN_PREDICATES`-Mapping wie `kaltblütig` → `cold_blooded`, `giftig` → `venomous`, `elektroantrieb` → `electric_powertrain`, …)
- `Fliegt X?` / `Kann_fliegen X?` → surface `"can fly"`
- `Schwimmt X?` / `Kann_schwimmen X?` → surface `"swims"`

Mehrkausale Konstruktionen mit Konnektoren oder Nebensätzen (`and`, `or`, `und`, `oder`, `if`, `when`, `weil`, `wenn`, Komma/Semikolon usw.) werden sowohl auf Satzebene als auch innerhalb extrahierter Entity-/Prädikat-Teile strikt abgewiesen.

| Funktion | Beschreibung |
| --- | --- |
| `parse_question(text)` | Versucht alle Patterns sequenziell; gibt `ParsedQuestion(predicate_surface, entity_surface, raw)` oder `None` zurück |
| `candidate_question_splits(text)` | Liefert alternative `(entity, predicate)`-Splits für mehrwortige Fragekörper zur eindeutigen Grounding-Disambiguierung in `Orchestrator` |

#### 2.5.2 Trace und Answer (`orchestrator/trace.py`)

Strukturierter Audit-Trail pro `ask()`-Call:

| Klasse | Inhalt |
| --- | --- |
| `TraceEvent` | Ein Pipeline-Schritt: `step`, `summary`, `detail`, `duration_ms`, `ok` |
| `Trace` | Liste der TraceEvents für eine Frage |
| `Verdict` | Endergebnis: `holds`, `clingo_verdict`, `clingo_reason`, `lnn_consistency`, `lnn_uncertainty`, `flag`, `human_answer` |
| `Answer` | Top-Level: `question`, `parsed_predicate`, `parsed_entity`, `verdict`, `trace` |

Flag-Werte:
- `agreement` — Clingo + LNN stimmen überein
- `disagreement` — Clingo-Verdict steht, aber LNN flaggt als
  strukturell verdächtig
- `uncertain` — LNN-σ zu hoch oder LNN nicht verfügbar
- `ungrounded` — Frage konnte nicht zum KG gemappt werden

#### 2.5.3 Reconciler (`orchestrator/pipeline.py:_reconcile`)

Schwellwerte (anpassbar als Konstanten oben in der Datei):
- `LNN_CONFIDENT_HIGH = 0.7`
- `LNN_CONFIDENT_LOW  = 0.3`
- `LNN_HIGH_UNCERTAINTY = 0.1`

Logik:
1. Wenn `σ ≥ HIGH_UNCERTAINTY` → `uncertain` (LNN bringt kein Signal)
2. Sonst wenn `(P > 0.5) == clingo_holds` → `agreement` (strong wenn
   P im Hoch/Niedrig-Band)
3. Sonst → `disagreement` (Symbolik gewinnt, LNN flaggt Review)

#### 2.5.4 Orchestrator (`orchestrator/pipeline.py`)

| Funktion | Beschreibung |
| --- | --- |
| `_project_root()` | Path-Helper |
| `_trained_lnn()` | LRU-cached: lazy-imports lnn.train, trainiert einmal pro Prozess. Returns None wenn der `lnn`-Extra nicht installiert ist — der Orchestrator degradiert dann zu symbolic-only |
| `_lnn_predict(model, entity_id, pred)` | Lazy-import Wrapper für lnn.inference.predict |
| `_reconcile(clingo_holds, p, sigma)` | Gibt (flag, human-readable assessment) zurück |
| `Orchestrator.__init__(grounder=None)` | Holds grounder + KG |
| `Orchestrator.ask(question, run_lnn=True)` | Hauptpfad: 7 Schritte (parse → ground → asp_predicate → clingo → lnn → reconcile → format). Jeder Schritt ein TraceEvent |
| `Orchestrator.ask_with_context(question, *, known_at=None, valid_at=None, location=None, ...)` | Teilt Parse, Grounding (inkl. `candidate_question_splits`-Disambiguierung) und `StructuredQuery`, unterstützt sowohl KG-Properties als auch `DefeasibleRule`-Ableitungen (`derived` bzw. `ab_*` als `unknown`), wendet optionale Zeit-/Orts-Scopes geschlossen an und speichert bei Erfolg über `WorkspaceStore` (bei Parse-/Grounding-/Scope-/Query-Fehlern ohne Snapshot) |
| `Orchestrator._asp_predicate_for(symbol_id)` | Mapping grounded symbol → ASP predicate name: Rule → consequent_predicate, Property → has_<id>, Concept → concept id |
| `Orchestrator._ungrounded_answer(...)` | Fallback wenn parse/ground/clingo fehlschlagen |
| `Orchestrator._format_human_answer(...)` | NL-Antwort aus Clingo-Reason + Reconcile-Message |
| `ask(question)` | Convenience: nutzt Default-Singleton |
| `ask_with_context(question, *, known_at=None, valid_at=None, location=None, ...)` | Convenience für `Orchestrator.ask_with_context` über den Default-Singleton |

#### 2.5.5 Smoke-Test (`orchestrator/smoketest.py`)

8 End-to-End-Cases inklusive Pinguin-Test in EN und DE, Sperling
(positiver Default), Schnabeltier (live_birth-Exception), Hund (no rule
applies), out-of-grammar, unknown entity.

#### 2.5.6 Neuen Frage-Pattern hinzufügen

1. Regex in `orchestrator/question.py` definieren (vor `RE_IS_BODY` einordnen, falls ein expliziter Artikel oder ein unäres Muster Vorrang braucht)
2. Handler-Block in `parse_question()` (und bei Bedarf `_split_trailing_body` / `candidate_question_splits`)
3. Unit-Test in `orchestrator/test_question.py` sowie End-to-End-Case in `smoketest.py`
4. Falls neues Mehrwort-Prädikat oder Verb-/Adjektiv-Mapping: in `_MULTI_WORD_PREDICATES`, `_DE_TO_EN_VERBS` bzw. `_DE_TO_EN_PREDICATES` ergänzen

### 2.5.7 LIR Parser (`lnn/lir_parser.py`)

LLM-basierter NL->LIR-Parser (Logic Intermediate Representation).
Bei gesetztem `GEMINI_API_KEY` nutzt er Gemini über die OpenAI-kompatible
Google-AI-Studio-Schnittstelle; sonst verwendet er optional `OPENAI_API_KEY`
mit GPT-4o-mini. Ohne erfolgreichen LLM-Aufruf folgt der lokale heuristische
Parser für bekannte Muster und zuletzt komplette Sentence-als-Atom.

| Funktion | Beschreibung |
| --- | --- |
| `parse_to_lir(text)` | Gibt `LIRNode` zurück. Nutzt Gemini (`GEMINI_API_KEY`, `GEMINI_MODEL`) vor OpenAI, dann lokalen Heuristik-/Atom-Fallback |

### 2.5.8 Investigative Agent (`orchestrator/agent.py`)

**Zweck:** Automatische Fakten-Verifikation via Google Scholar (Serper) +
GPT-4o-mini-Analyse. Wird vom Reconciler bei `disagreement` oder hoher
Unsicherheit getriggert.

| Funktion / Klasse | Beschreibung |
| --- | --- |
| `InvestigativeAgent.__init__(trust_threshold=0.75)` | STS-Schwellwert für Übernahme |
| `InvestigativeAgent.investigate(entity_id, predicate, context_reason)` | Hauptmethode: Serper-Suche → LLM-Analyse → STS → YAML-Schreiben |
| `InvestigativeAgent._call_search_api(query, entity_id, predicate)` | Serper Scholar API oder Mock für Test-Entitäten |
| `InvestigativeAgent._analyze_results(results, entity, predicate, reason)` | GPT-4o-mini extrahiert Paper-Metadaten + Quote; Fallback auf Heuristik |
| `InvestigativeAgent._write_to_kg(entity_id, predicate, source, quote)` | Persistiert in `facts/animals.yaml` + `ontology/sources.yaml` |
| `auto_rebuild_and_train()` | Cache-leeren → `m3.build.build()` → `lnn.train.train()` |

### 2.5.9 Scholar Crawler (`orchestrator/crawler.py`)

**Zweck:** Autonome Bootstrap-Pipeline: Literatur-Durchforstung →
Ontologie-Extraktion → KG-Integration.

| Funktion / Klasse | Beschreibung |
| --- | --- |
| `ScholarCrawler.__init__()` | Lädt SERPER_API_KEY, erzeugt OntologyBootstrapper |
| `ScholarCrawler.crawl_and_bootstrap(topic)` | Hauptmethode: fetch articles → text_corpus → bootstrap_from_text → rebuild |
| `ScholarCrawler._fetch_articles(topic)` | Serper Scholar API oder Mock für Test-Topics |

### 2.5.10 Ontology Bootstrapper (`m3/bootstrapper.py`)

**Zweck:** Extrahiert neue ontologische Elemente aus wissenschaftlichen
Texten via GPT-4o-mini.

| Funktion / Klasse | Beschreibung |
| --- | --- |
| `OntologyBootstrapper.__init__()` | Lädt OPENAI_API_KEY |
| `OntologyBootstrapper.bootstrap_from_text(text)` | GPT-4o-mini extrahiert concepts, properties, rules, entities, assertions |
| `OntologyBootstrapper._integrate_data(data)` | Schreibt in YAML-Dateien + `build/ontology_evolution.log` |

Das `BOOTSTRAP_PROMPT` definiert das JSON-Schema für die Extraktion:
concepts (mit subClassOf), properties, defeasible rules (mit ab_marker),
entities (mit instanceOf), assertions (mit quote).

### 2.5.11 Curiosity Loop (`orchestrator/curiosity_loop.py`)

**Zweck:** Autonome Exploration. Scannt alle (entity, predicate)-Paare im KG,
findet die top-3 unsichersten via LNN MC-Dropout, untersucht #1 mit dem
InvestigativeAgent, rebuildet + retraint.

### 2.5.12 Safe Knowledge Growth (`orchestrator/knowledge_growth.py`)

**Zweck:** Kontrolliertes autonomes Wachstum über Google-Scholar-Suche, ohne
direkte ungeprüfte Schreibzugriffe des LLM auf den Knowledge Graph. CLI (`main()`)
und `create_growth_service()` teilen sich `Grounder`, `build_kg_context`
(`--max-context-nodes`, `--max-context-chars`), opt-in `document_loader`
(`--fetch-documents` / `LOGOS_ENABLE_DOCUMENT_FETCH=1`) sowie den atomaren
Publikationspfad über `stage_build` und `Publisher.publish(...)`.

| Öffentliche Schnittstelle | Beschreibung |
| --- | --- |
| `CandidateRepository` | Akkumuliert Evidenz pro normalisierter Aussage als auditierbares YAML unter `candidates/` |
| `SerperScholarSearch.search(query, limit)` | Liefert verlinkte Publikationen aus dem Scholar-Endpunkt |
| `OpenAIClaimExtractor.extract(topic, papers)` | Extrahiert nur strukturierte Aussagen und Textbelege (mit KG-Kontext aus `build_kg_context`); entscheidet nicht über Freigaben |
| `PromotionPolicy.evaluate(candidate)` | Prüft Unabhängigkeit, Peer Review, STS, Gesamtkonfidenz und Konfliktmarge deterministisch; bloße Snippets werden nie promoviert |
| `GrowthService.run(topics, config)` | Erzwingt Domain-Modus, Anfrage-/Paper-/Promotionsbudgets, `Grounder`-Grounding und `dry_run` |
| `YamlFactPromoter.promote(candidate, confidence)` | Schreibt freigegebene Fakten samt versionierten Quellen atomar über `stage_build` + `Publisher` |
| `DecisionBatchService` | Listet `needs_review`-Kandidaten / Batches (`review list`) und validiert/veröffentlicht explizit freigegebene `EntityProposal`- & `OntologyProposal`-Batches (`review approve`) |

`growth.yaml` schaltet zwischen `bounded` (Standard mit Domain-Allowlist) und
`open`. Der offene Modus erweitert nur den Recherchebereich; neue Entitäten sowie
Ontologie- und Regeländerungen landen im Staging (`needs_review`) und
benötigen einen expliziten `ReviewDecision(..., approved=True)`-Lauf über
`orchestrator.knowledge_growth review approve --approve`.

### 2.5.13 Source Trust Score (`m3/smoketest_milestone1.py`)

**Zweck:** Validiert STS-Berechnung (Source Trust Score), Versionierung und
Assertion-Weight-Mapping.

Testet:
- STS-Berechnung aus Source-Metriken (citations, impact_factor, peer_reviewed)
- Version-Management bei Updates
- Weight-Mapping auf Assertion-Ebene

### 2.5.14 Neue Agent-Commands

| Command | Was |
| --- | --- |
| `uv run python -m orchestrator.smoketest_v2` | Testet InvestigativeAgent + Weak Constraints |
| `uv run python -m orchestrator.smoketest_v3` | Testet ScholarCrawler Bootstrap |
| `uv run python -m orchestrator.curiosity_loop` | Autonome Exploration starten |
| `uv run python -m orchestrator.knowledge_growth --topic "..." --domain biology --project-root . --dry-run` | Scholar-Wachstum mutationsfrei prüfen (`--fetch-documents` optional für allow-listed Volltexte) |
| `uv run python -m orchestrator.knowledge_growth review list --project-root . --status needs_review` | Offene `needs_review`-Kandidaten und Decision-Batches auflisten |
| `uv run python -m orchestrator.knowledge_growth review approve --project-root . --batch <batch> --decision ontology_change --reviewer <id> --reason "..." --approve` | Geprüften `DecisionBatch` samt `EntityProposal`/`OntologyProposal` atomar veröffentlichen |
| `uv run python -m orchestrator.context_workspace --help` | Workspace-Snapshot als JSON-Bericht ausgeben |
| `uv run python -m orchestrator.context_workspace_pilot` | Offline-Snapshot-/Replay-Pilot prüfen |
| `RUN_LIVE_SCHOLAR=1 uv run pytest -q orchestrator/test_live_scholar.py` | Opt-in Live-Test mit echten Scholar-/OpenAI-Anfragen |
| `uv run python -m lnn.smoketest_parser` | Testet LIR Parser (LLM + Fallback) |
| `uv run python -m lnn.train_siamese` | Trainiert Siamese Logic Embeddings |
| `uv run python -m m3.smoketest_milestone1` | Testet STS + Versioning |

### 2.5.15 Context Workspace (`orchestrator/context_workspace.py`)

Ein Context Workspace ist ein begrenzter Analyse-Snapshot, getrennt vom veröffentlichten KG. `ContextWorkspace` speichert stabile IDs, KG-Fingerprint, Prämissen, Quellenreferenzen, Gegenbelege, offene Lücken und Scope. `analysis_status` (`complete`, `incomplete`, `conflicted`, `blocked`) beschreibt die Analyse; `status` (`open`, `answered`, `blocked`, `archived`) beschreibt ihren Lebenszyklus. `unknown` bleibt unbekannt und ist keine Negation.

`build_context_workspace(kg, question, queries, ...)` ergänzt höchstens `max_assertions` deterministisch ausgewählte direkte und benachbarte Aussagen. `known_at` und `valid_at` werden über die bestehende KG-Abfragesicht angewandt. Ortsangaben sind gegroundete Entity-IDs und werden über die Entity-Relation `located_in` als Bedingung ausgewertet. Fehlt die Relation oder Entity, schlägt der Aufbau geschlossen fehl. Alle Prämissen eines Workspace müssen denselben Wissens- und Gültigkeitszeitpunkt verwenden.

`WorkspaceStore` schreibt unveränderliche JSON-Snapshots unter `context_workspaces/`; der Fingerprint identifiziert den vollständigen Snapshot. `save(..., dry_run=True)` berechnet Ziel und Fingerprint ohne Dateischreibvorgang. Vorläufige Kandidaten, Ableitungen und Gegenbelege haben keinen globalen Assertion-Verweis. Ein Workspace verändert den KG nur über den bestehenden Review-/Promotion-/Publisher-Pfad. Python-Aufrufer verwenden `WorkspaceStore(default_workspace_dir()).save(workspace)` und übergeben den zurückgegebenen Fingerprint an den Report-Befehl.

```bash
uv run python -m orchestrator.context_workspace --help
uv run python -m orchestrator.context_workspace report <context-id> <sha256-fingerprint>
uv run python -m orchestrator.context_workspace_pilot
```

Der CLI-/MCP-Bericht enthält Prämissenstatus, Quellen-IDs, Gegenbelege und Lücken, aber keine Dokumentpassagen oder Zugangsdaten. MCP-Tools: `ask_with_context(question, known_at=None, valid_at=None, location=None)` (erstellt und speichert einen Snapshot für unterstützte EN/DE-Fragen inklusive mehrwortiger/umlauthaltiger Entitäten wie `"Can white stork fly?"` oder `"Schwimmt Großer Tümmler?"` mit eindeutiger Entity- sowie Property- oder `DefeasibleRule`-Erdung; liefert Antwortstatus, kompakte `workspace_summary`, `context_id` sowie SHA-256-`fingerprint`, wobei Regelableitungen als `derived` getrennt von `accepted_assertion` gespeichert und blockierte Defaults `ab_*` als `unknown` markiert werden) und `context_workspace_report(context_id, fingerprint)` (Berichtswiederabruf). Der zugehörige Pi-Skill liegt unter `.pi/skills/context-workspace/SKILL.md`.

**Grenzen:** Die Nachbarschaftsanalyse ist begrenzt und deterministisch, kein vollständiger Kausalitäts- oder Theorembeweis. `ask_with_context(...)` unterstützt nur Frageformen der erweiterten Grammatik (`orchestrator/question.py`) mit eindeutiger Entity- und Property-/Rule-Erdung; bei Parse-, Grounding- oder Relations-/Scope-Fehlern (einschließlich reiner Konzepte ohne Property/Regel sowie ungültiger/unbekannter `known_at`-, `valid_at`- oder `location`-Werte) wird ein Klärungs-/Fehlerstatus zurückgegeben und kein Snapshot gespeichert. Ein vollständiger Workspace-Status beweist weder kausale Vollständigkeit noch, dass das KG alle relevanten Fakten enthält. Fehlende Kanten und blockierte Defaults (`ab_*`) bleiben unbekannt. Gültigkeitsintervalle mit unsicherer Präzision und Aussagen ohne passende Ortsbedingung werden nicht als passende kontextuelle Bestätigung verwendet. Das `located_in`-Modell verlangt einen expliziten KG-Ortsbezug; es löst keine Geokodierung oder Orts-Hierarchie auf. Für reine Taxonomie-Konzepte ohne KG-Property oder Defeasible Rule dient weiterhin das lesende Tool `query(predicate, entity)`.

---

### 2.6 Dashboard — Visuelle Validierung

**Ordner:** `dashboard/`

**Zweck:** Eine self-contained HTML-Seite, die die gesamte Pipeline für
einen Menschen nachvollziehbar macht. Kein Server, keine externen Requests
(CSP-sicher) — alle Daten sind als JSON eingebettet. Drei Panels:

1. **Trace-Viewer** — jeder geteilte Testfall (`dashboard/cases.py`) mit
   Pass/Fail (erwartetes vs. tatsächliches `holds`) und ausklappbarem
   Pipeline-Trace (parse → ground → clingo → lnn → reconcile) inkl.
   Step-Detail-JSON. Filterbar nach Domäne.
2. **Concept-DAG** — interaktiver Taxonomie-Baum (subClassOf) mit
   Entity-Zählern (direkt/Subtree) und Drill-down auf Instanzen;
   defeasible Regeln als eigene Karten mit farblich hervorgehobenen
   ab_marker-Ausnahmen.
3. **LNN-Uncertainty** — P(consistent)-vs-σ-Scatter (Farbe =
   Übereinstimmung mit Clingo), Trainingskurve und Overfit-Gate-Balken.
   Braucht die `lnn`-Extra; ohne torch **graceful degrade** (Hinweis
   statt Absturz).

Ein **Provenance-Banner** (KG-Hash + Timestamp + Regenerier-Kommando)
macht sichtbar, dass die Seite ein Snapshot ist.

| Datei | Inhalt |
| --- | --- |
| `dashboard/cases.py` | Geteilte E2E-Fälle (Frage, `expected_holds`, Domäne). Genutzt von Generator UND `orchestrator.smoketest_domains` |
| `dashboard/build.py` | Generator: `collect_traces` (offline via `investigate=False`), `collect_taxonomy`, `collect_lnn` (graceful degrade), schreibt `build/dashboard.html` + `build/dashboard_data.json` |
| `dashboard/template.py` | Dark-Theme HTML/CSS/JS (inline-SVG), `render(data, standalone)` |

```
uv run python -m dashboard.build            # trainiert LNN + rendert (voll)
uv run python -m dashboard.build --no-lnn   # ohne LNN-Panels (schnell, torch-frei)
```

**Wichtig — Snapshot:** Das Dashboard ist eine Momentaufnahme des KG zum
Zeitpunkt der Generierung. Nach jeder YAML-Änderung neu bauen (`m3.build`)
und den Generator erneut laufen lassen. Der KG-Hash im Banner zeigt, zu
welchem Stand die Seite gehört.

---

## 3. Entwicklungs-Guide

### 3.1 Eine neue Entität hinzufügen

Beispiel: Adler „falcor" (existing concept `eagle`).

1. In `facts/animals.yaml` anhängen:
   ```yaml
   - id: falcor
     labels: [Falcor]
     instanceOf: eagle
   ```
2. `uv run python -m m3.build`
3. `uv run python -c "from orchestrator.pipeline import ask; print(ask('Can falcor fly?').verdict.human_answer)"`
   → erwartete Antwort: „Yes."

### 3.2 Eine neue Default-Regel hinzufügen

Beispiel: „Vögel haben Federn" als Default mit Ausnahme.

1. Neues Property in `ontology/properties.yaml`:
   ```yaml
   - id: feathers
     label: feathers
   ```
2. Neue Rule in `rules/defeasible.yaml`:
   ```yaml
   - id: birds_have_feathers
     strength: default
     antecedent_concept: bird
     ab_marker: ab_feathers
     consequent_predicate: has_feathers
     description: Birds typically have feathers.
   ```
3. Falls Ausnahmen: in den betroffenen Entitäten `abnormalFor:
   [birds_have_feathers]` setzen.
4. `uv run python -m m3.build && uv run python -m m3.verify`

### 3.3 Eine neue Konzept-Taxonomie

Beispiel: Fische als neuer Animal-Subtree.

1. In `ontology/concepts.yaml`:
   ```yaml
   - id: fish
     label: Fish
     subClassOf: [animal]
   - id: salmon
     label: Salmon
     subClassOf: [fish]
   ```
2. Falls Fisch-spezifische Defaults: Rules wie oben in 3.2.
3. Rebuild + Verify.

### 3.4 LNN nach Domain-Änderung

Sobald die Anzahl Entitäten signifikant gestiegen ist (Faustregel >50%):
- `uv run python -m lnn.smoketest` — bestätigt dass auch nach
  KG-Wachstum das Modell sauber overfittet (V1-Erfolg-Kriterium).
- Falls Accuracy fällt: Sample-Verteilung in `lnn/samples.py` prüfen;
  evtl. `easy_neg_multiplier` reduzieren oder Walks vertiefen.

### 3.5 Eine fehlschlagende Inferenz debuggen

Wenn `ask("Can foo bar?")` ein unerwartetes Resultat liefert:

1. **Schritt 1: Was wurde geparst?**
   ```python
   from orchestrator.pipeline import ask
   a = ask("Can foo bar?")
   print(a.parsed_entity, a.parsed_predicate)
   ```
2. **Schritt 2: Wie wurde gegrounded?** Trace inspizieren:
   ```python
   for e in a.trace.events:
       print(e.step, e.summary, e.detail)
   ```
3. **Schritt 3: ASP-Programm direkt prüfen:**
   ```
   cat build/program.lp | grep "can_fly\|ab_fly\|<entity>"
   ```
4. **Schritt 4: Clingo direkt:**
   ```
   uv run clingo build/program.lp --opt-mode=enum 0
   ```
5. **Schritt 5: LNN-Signal in Isolation:**
   ```python
   from orchestrator.pipeline import _trained_lnn, _lnn_predict
   m = _trained_lnn()
   print(_lnn_predict(m, "<entity>", "<asp_predicate>"))
   ```

### 3.6 Neue MCP-Tool für Agenten

1. Funktion in `m3/tools.py` (pure Python, testbar)
2. Wrapper in `m3/mcp_server.py` mit `@mcp.tool(description=...)`
3. Test in `m3/smoketest_tools.py`

---

## 4. Architektur-Entscheidungen (warum so?)

| Entscheidung | Warum |
| --- | --- |
| **Defeasible Logic (ASP) statt klassische FOL** | Pinguin-Problem nativ lösbar; non-monotone Inferenz erlaubt graceful Revision wenn neue Exceptions auftauchen. Klassische FOL macht aus „Vögel fliegen" + „Pinguin ist Vogel" formal „Pinguin fliegt" — wir brauchen das *nicht* |
| **Kuratierter Domänen-KG, kein Web-Scrape** | Korrektheit > Coverage. Audit-Pflicht (für medizin/recht-artige Anwendung später) erfordert Provenance pro Fakt. Web-Extraction verbreitet Fehler |
| **YAML in git als Source-of-Truth** | Agent-readable, diffbar, versioniert, menschen-reviewbar. Die DB ist *Index*, nicht Truth |
| **KuzuDB + LanceDB embedded, nicht Neo4j/Qdrant Server** | Server-DBs sind nicht agent-friendly (Netzwerk-Calls, hidden state); Single-File-DBs lassen den Agenten den State direkt inspizieren |
| **BGE-small via FastEmbed (ONNX) statt sentence-transformers** | ONNX → kein torch nötig für Embeddings; M3 + M1 brauchen torch nicht; das hält die `core`-Dependency-Group schlank |
| **LNN als Klassifikator, nicht als Inferenz-Maschine** | Garantierte Beweis-Korrektheit bleibt bei Clingo. LNN liefert „strukturell plausibel?" als Meta-Signal — kann nie halluzinieren weil er nichts produziert, nur einschätzt |
| **LTC (Liquid Time-Constant) statt LSTM/Transformer** | Wenige Neuronen (~32), interpretierbar; kontinuierliche ODE-Dynamik handelt unvollständige Eingaben graceful; robust gegen Verteilungs-Verschiebung |
| **MC-Dropout statt Ensemble für Uncertainty** | Bei kleinem Modell billig (20 Forward-Passes < 1ms); kein zusätzliches Modell-Training; etablierte Methode (Gal & Ghahramani 2016) |
| **MCP-Server als Agent-Interface** | LLM-Agenten sprechen direkt mit dem KG via standardisiertem Protokoll; bessere Ergonomie als REST-API für conversational use cases |
| **Hard-Negatives aus `ab_marker`-Annotationen** | Genau diese strukturell-plausibel-aber-falschen Beispiele (Pinguin-can-fly) sind das wertvollste Trainings-Signal für den LNN. Zufalls-Negatives sind zu offensichtlich falsch |
| **uv für Dependencies** | Single tool für lock + sync + venv + python-versions; reproduzierbar; lazy-imports erlauben echte optional-deps (lnn ohne torch installable) |
| **Hatchling als build backend** | Modern, minimalkonfiguriert, multi-package-fähig (m1, m3, lnn, orchestrator alle als Top-Level-Packages eintragbar) |

Eine vollständigere Aufschlüsselung mit Pushback gegen frühere Optionen
steht im Plan-File unter §1 (Architektur), §2.1 (DB-Wahl), §2.5 (M2),
§6 (kritisches Sparring), §7 (Stack).

---

## 4. Evidence-aware growth und Offline-Kommandos

### 4.1 Sicherheitsvertrag

Automatische Recherche schreibt nur Kandidaten. `m3.tools` liefert `truth_status` (`confirmed`, `refuted`, `unknown`, `conflicted`) und setzt `holds` bei `unknown`/`conflicted` auf `null`; fehlende Ableitung ist keine Negation. Kandidaten, Quellen, Dokumentpassagen und Review-Entscheidungen bleiben auditierbar.

### 4.2 Staging, Veröffentlichung und Recovery

`uv run python -m m3.build` baut zunächst einen separaten Stand mit gemeinsamem YAML-Fingerprint und veröffentlicht ihn erst nach erfolgreichem ASP-, Kuzu- und Lance-Build. `m3.publisher` koordiniert Leser/Schreiber über `.publication.lock`, Journal und Backups. Bei einem Abbruch:

```bash
uv run python -m m3.publisher --project-root . --recover
```

Manuelle YAML-Änderungen nach einer Veröffentlichung erzeugen einen Baseline-Konflikt und werden nicht stillschweigend gelesen.

### 4.3 Seed, Migration und Build

Empfohlener Ablauf für domänenübergreifendes Startwissen (`biology`, `materials`, `vehicles`) und kanonische Überführung:

```bash
# 1. Wikidata-Seeds (Vorschau ist Standard, danach explizite Freigabe mit --approve)
uv run python -m m3.wikidata --seed-dir datasets/biology/wikidata-seed-world --project-root . --approve
uv run python -m m3.wikidata --seed-dir datasets/materials/wikidata-seed --project-root . --approve
uv run python -m m3.wikidata --seed-dir datasets/vehicles/wikidata-seed --project-root . --approve

# 2. Legacy-Properties idempotent in kanonische Assertions überführen
uv run python -m m3.migration --project-root .
uv run python -m m3.migration --project-root . --apply --confirm

# 3. Laufzeitindizes (ASP, KuzuDB, LanceDB) neu bauen und verifizieren
uv run python -m m3.build
uv run python -m m3.verify
```

Die Wikidata-Seeds sind begrenzt, eingefroren und Prüfsummen-geprüft; die Vorschau bleibt mutationsfrei (`m3.wikidata` ohne `--approve`). Migrationen verlangen `--confirm`, sichern betroffene Dateien unter `migration/backups/` und sind beim zweiten Lauf ein No-op. `Wikidata` wird ausschließlich als `manual`-Provenance (`peer_reviewed: false`) erfasst, niemals als Peer-Review-Evidenz.

### 4.4 Pilotgrenzen

`uv run python -m orchestrator.pilot` führt den Offline-Biologie-Pilot über Seed, zwei Wachstumsläufe, Konfliktkontrollen und historische Revisionen aus. `uv run python -m orchestrator.context_workspace_pilot` prüft zwei lokale Workspace-Snapshots, Fingerprint-Replay und null globale KG-Mutationen. Der Pilot belegt nur die eingefrorenen Fixtures. Live-Publikationsabruf ist ausschließlich über den ausdrücklich aktivierten Dry-run vorgesehen. LNN-Training bleibt optional; unbekannte oder widersprüchliche Labels werden nicht als binäre Negative trainiert.

### 4.5 Live-Publication-Gate

Der Live-Dry-run ist ausschließlich opt-in und bleibt mutationsfrei. Er lädt nach Scholar-Discovery nur explizit erlaubte öffentliche HTTPS-Quellen; zusätzliche Hosts werden über `LOGOS_PUBLICATION_HOSTS` kommasepariert konfiguriert. `LOGOS_OPENAI_MODEL` wählt das zugängliche Extraktionsmodell.

```bash
uv run python -m orchestrator.live_dry_run \
  --project-root . \
  --topic "honey bee powered flight" \
  --domain biology \
  --enable
```

`not_run` und `pending_access` sind erwartete Zustände ohne Live-Zugang. `blocked` bedeutet, dass mindestens ein Abruf-, Modell- oder Belegfehler vorlag; es wurden keine Kandidaten, Quellen, Indizes oder Promotions geschrieben. Der Gate bevorzugt Open-Access-/PMC-Eingänge; nur exakte Passagen aus der gespeicherten Dokumentversion werden als Beleg akzeptiert. HTTP-403/418, nicht verfügbare Modelle und erfundene/paraphrasierte Zitate bleiben sichtbare Gate-Fehler.

### 4.6 Incentive-Ledger

Der Incentive-Ledger ist eine interne Forschungsmetrik neben dem KG. Er bewertet Neuheit, Quellenqualität, Unabhängigkeit, Konfliktlösung, Wiederverwendung und Stabilität. Rewards ändern niemals `truth_status`, Promotion-Gates oder Review-Entscheidungen und sind weder Geld noch Token.

```bash
uv run python -m orchestrator.knowledge_growth \
  --topic "honey bee powered flight" \
  --domain biology \
  --dry-run \
  --reward-preview
uv run python -m orchestrator.incentive_pilot
```

Dubletten, synthetische Quellen, Selbstreferenzen, ungeprüfte Kandidaten und zurückgezogene Evidenz werden gehalten oder zurückgenommen. Öffentliche Identitäten und Salden werden nicht berichtet; der Offline-Pilot verwendet anonymisierte Beitragende.

---

## 5. Glossar

| Begriff | Bedeutung |
| --- | --- |
| **ASP** | Answer Set Programming — logische Programmiersprache mit stable-model-Semantik. Erlaubt nicht-monotone Inferenz via Negation-as-Failure |
| **Defeasible Logic** | Non-monotone Logik mit Defaults und expliziten Ausnahmen. „X are typically Y" lässt sich durch spezifischere Information überschreiben |
| **Default Logic** | Reiter 1980: Logik mit Default-Regeln „A : B / B" — wenn A gilt und B konsistent angenommen werden kann, gilt B. Defeasible Logic ist eine Variante davon |
| **Negation-as-Failure (NAF)** | `not p` ist wahr wenn p im stable model nicht ableitbar ist. Operational, nicht logisch — Schlüssel zur defeasible-Idiom in ASP |
| **ab_marker** | Convention in unserer Repräsentation: jedem Default-Konsequent ist ein Marker `ab_<predicate>` zugeordnet. Eine Entity die in diesem Marker auftaucht ist eine bekannte Exception |
| **Stable Model** | Eine Lösung eines ASP-Programms: eine minimale Menge von Atomen die konsistent mit allen Regeln ist |
| **Grounding (Symbol Grounding)** | Mapping von Surface-Strings („Vogel", „bird", „Pinguin") zu konkreten KG-Node-IDs |
| **NCP (Neural Circuit Policy)** | Strukturierte Konnektivitäts-Topologie für LTC-Cells (Lechner & Hasani 2020). Wenige aber gut-verschaltete Neuronen |
| **LTC (Liquid Time-Constant)** | Hasani et al. 2020 — kontinuierliche Neural-Network-Cell auf ODE-Basis. Wenige Parameter, interpretierbar, robust |
| **MC-Dropout** | Monte-Carlo Dropout (Gal & Ghahramani 2016): Dropout an im Inference, mehrere Forward-Passes, Std der Outputs ist eine kalibrierte Uncertainty-Schätzung |
| **IR** | Intermediate Representation — die Pydantic-Schema-Familie in `m1/ir.py` die M1's Output und M2/M3's Input definiert |
| **Self-Checking Loop** | Der Orchestrator-Pfad: jede Antwort wird sowohl symbolisch (Clingo) als auch strukturell (LNN) geprüft; Disagreement = Review-Flag |
| **Reconciler** | Die kleine Logik in `_reconcile()` die Clingo + LNN zu einem `flag` ∈ {agreement, disagreement, uncertain, ungrounded} kombiniert |
| **MCP** | Model Context Protocol — Anthropic-Spec für AI-Agent-Tool-Integration. Unser MCP-Server in `m3/mcp_server.py` exponiert KG- und Context-Workspace-Tools |
| **FastEmbed** | Qdrant's leichtgewichtige Embedding-Lib auf ONNX-Basis. Kein torch-Dependency |
| **BGE-small-en-v1.5** | Beijing Academy of AI's Open-Source-Embedding-Modell (384-dim). State-of-the-art für seine Größe |
| **Maxime** | (geplant, M4 Phase A) Unveränderliche Axiome — physikalische Gesetze, gesellschaftliche Werte, KI-Gesetze. Cannot be overridden by KG-Promotionen. Reflection-Mode erlaubt kontrafaktisches Reasoning auf explizite Anfrage |
| **Second Brain / M4** | (geplant) Kurzzeitgedächtnis: markdown-Inbox mit periodischer Konsolidierung. Causality-Check + Maxime-Check vor Promotion zu M3 |
| **Domain-Bundle** | Ein in sich geschlossenes Verzeichnis `datasets/<domain>/` mit den fünf Typ-Dateien (concepts/properties/rules/entities/sources). Der Loader merged alle Bundles in einen gemeinsamen Namespace pro Knotentyp. Siehe DOCS.md 2.2.11 |
| **Dashboard** | Self-contained HTML-Seite (`dashboard/`) zur visuellen Validierung der Pipeline. Generator: `python -m dashboard.build`. Drei Panels: Trace-Viewer, Concept-DAG, LNN-Uncertainty. Siehe DOCS.md 2.6 |
| **Provenance-Banner** | Kopfzeile des Dashboards mit KG-Hash (Content-Hash über alle Knoten-ids), Generierungs-Zeitpunkt und Regenerier-Kommando. Macht den Snapshot-Charakter der Seite ehrlich sichtbar |
| **Trace-Viewer** | Das Test-&-Traces-Panel des Dashboards: pro Testfall Pass/Fail (erwartetes vs. tatsächliches `holds`) plus ausklappbarer Pipeline-Trace (parse → ground → clingo → lnn → reconcile) mit Step-Details |
| **Concept-DAG** | Die interaktive Taxonomie-Ansicht des Dashboards: hierarchischer Concept-Baum (subClassOf) mit Entity-Zählern (direkt/Subtree) und Drill-down auf Instanzen; ab_marker-Ausnahmen farblich hervorgehoben |
| **Graceful Degrade** | Verhalten des Dashboard-Generators (und des Orchestrators) ohne die `lnn`-Extra: alle torch-freien Teile werden voll gerendert, die LNN-Panels zeigen einen Installationshinweis statt zu brechen |

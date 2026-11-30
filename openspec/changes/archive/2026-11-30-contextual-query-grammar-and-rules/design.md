## Context

Siehe `proposal.md` für Problemstellung und Umfang. Aktuell schränkt `orchestrator/question.py` Entitäten auf `[A-Za-z_][A-Za-z0-9_]*` ein (keine Leerzeichen, Bindestriche oder Umlaute) und kennt im Deutschen nur `Kann X <verb>?` und `Fliegt X?`. Gleichzeitig verlangt `Orchestrator.ask_with_context(...)` zwingend eine `kg.properties`-ID (`_relation_id_for`) und verwirft `DefeasibleRule`-Ziele wie `birds_fly` als `query_error`; zudem exponiert `m3/mcp_server.py:ask_with_context` weder Zeit- noch Orts-Parameter.

## Goals / Non-Goals

**Goals:**
- Deterministische Unterstützung von Mehrwort-, Bindestrich- und Unicode-/Umlaut-Entitäten in `orchestrator/question.py` ohne LLM-Pflicht.
- Erweiterte deutsche Ja/Nein-Muster (`Fliegt`, `Schwimmt`, `Ist ... ein/eine ...`, `Hat ...`) und Verb-Mappings (`fliegen`, `schwimmen`, `atmen`, `leiten`, `brennen`, `isolieren`, ...).
- Integration von `DefeasibleRule`-Abfragen in `ask_with_context` und `ContextWorkspace` unter Wahrung der epistemischen Trennung (`derived` vs. `accepted_assertion`, blockierter Default bleibt `unknown`, keine globale Mutation).
- Rückwärtskompatible Erweiterung von `m3.tools.ask_with_context` und `m3.mcp_server.ask_with_context` um optionale `known_at`, `valid_at` und `location` Parameter.

**Non-Goals:**
- Keine allgemeine Freitext- oder Multi-Hop-NL-Grammatik; out-of-grammar-Eingaben bleiben deterministisch `parse_error`.
- Keine automatische Geokodierung von Ortsnamen außerhalb der expliziten `located_in`-Entity-Erdung.
- Keine stillschweigende Umwandlung von blockierten Defaults (`ab_*`) in `refuted` oder von Regelableitungen in unabhängige Evidenz.

## Decisions

### 1. Deterministischer Mehrwort-Parser über verb- bzw. konstruktionsbasierte Anker
- **Entscheidung:** Muster in `orchestrator/question.py` matchen Entitäts-Surfaces über konstruktionsspezifische Anker (z. B. letztes Wort/Suffix nach dem Entitätsnamen für `Can <entity> <verb>?`, `Is <entity> (a|an|ein|eine) <concept>?`, `Has/Have/Hat <entity> <property>?`, `Does/Do <entity> <predicate>?`, `Kann <entity> <verb>?`, `Fliegt/Schwimmt <entity>?`). Bei `Can <entity> <verb>?` / `Kann <entity> <verb>?` bildet das Verb (bzw. Verb+Rest, wenn bekannt wie `live birth` / `breathe water`) den rechten Anker; für `Does/Do <entity> <pred>?` wird zuerst gegen mehrteilige bekannte Token-/Underscore- oder Suffix-Prädikate (z. B. `burns_fuel`, `biologically_essential`, `has_wheels`, `breathes_water`, `live_birth`) oder das letzte Prädikat-Segment gesplittet.
- **Alternative:** Rein kontextfreies Regex auf das erste Token -> verworfen, weil dadurch `White Stork`, `VW Golf` oder `Großer Tümmler` unparsebar bleiben.

### 2. Defeasible-Rule-Unterstützung im `ContextWorkspace` über abgeleitete Prämissen
- **Entscheidung:** Wenn `Orchestrator.ask_with_context(...)` statt einer direkten `kg.properties`-ID auf eine `DefeasibleRule` (oder ein `Concept` mit zugehöriger Regel) groundet und kein expliziter direkter-only Zeit-/Orts-/Objekt-Filter eine kanonische Assertion erzwingt, evaluiert der Pfad zusätzlich `kg_tools.query(asp_predicate, entity=ent_term.symbol_id)` und übergibt das symbolische Ableitungsergebnis (Regel-ID, `ab_marker`, `truth_status`, `source_ids`) kontrolliert in den `ContextWorkspace`:
  - Greifender Default -> `PremiseEntry(kind="derived", status="confirmed", ...)` mit Referenz auf die Regelquelle(n), ohne ein `ContextEvidence` mit unabhängigem Evidenzgewicht vorzutäuschen oder globale `assertions` zu schreiben.
  - Blockierter Default (`ab_*` ohne explizite Negation) -> `truth_status="unknown"`, `holds=None`, `PremiseEntry(status="unknown")` + offene `ContextGap` mit Begründung der blockierenden Ausnahme und fehlender direkter Negativ-Evidenz.
  - Zusätzlich angegebene Zeit-/Orts-Filter (`known_at`, `valid_at`, `location`) prüfen wie bisher gegen `kg.assertions` / `located_in`; bei reinen Regelabfragen ohne zeitlich/räumlich qualifizierte Assertions wird fehlende Scope-Abdeckung explizit als `unknown` / offene Lücke ausgewiesen statt falsch bestätigt.
- **Alternative:** Regelabfragen weiterhin komplett als `query_error` blockieren -> verworfen, da Alltagsfragen wie `Can chicken fly?` oder `Can white stork fly?` genau den Kern von Logos über MCP ausmachen.

### 3. Optionale Scope-Parameter auf MCP & Python-Wrapper
- **Entscheidung:** `m3.tools.ask_with_context(question, known_at=None, valid_at=None, location=None)` und der FastMCP-Wrapper `m3/mcp_server.py:ask_with_context` erhalten optionale Standardparameter (`None`). `location` groundet (falls gesetzt) über den `Grounder` / exakte Entity-ID auf eine KG-Entity und erzeugt `ContextScope(location=..., known_at=..., valid_at=...)`. Ungültige Datums-/Location-Angaben schlagen geschlossen als `query_error` fehl, ohne einen Snapshot zu speichern.
- **Alternative:** Nur natürlichsprachliches Parsing von `in Berlin 2020` -> verworfen als alleinige Lösung, da strukturierte optionale Tool-Parameter für MCP-Clients viel robuster und fehlersicherer sind; einfache eindeutige Suffixe können bei Bedarf ergänzend gemappt werden.

## Risks / Trade-offs

- **[Mehrdeutiger Split bei `"Does <multi-word entity> <multi-word predicate>?"`]** → Mit klaren Verb-/Unterstrich-/Suffix-Heuristiken und Fallbacks über `Grounder`-Lexikon-Kandidaten (beide Split-Kandidaten prüfen oder deterministisch anhand bekannter Prädikate splitten) minimieren; bei Mehrdeutigkeit lieber sauber abbrechen als falsch zerlegen.
- **[Kompatibilität von `build_context_workspace` ohne `StructuredQuery`]** → `StructuredQuery` bleibt optional bzw. neben einer expliziten `rule_derivation`-Struktur erhalten, sodass alle bestehenden Aufrufer und Snapshots stabil bleiben.
- **[Reine Konzeptfragen (`Is pingu a bird?`)]** → Klar abgrenzen: Entweder gezielt als Taxonomie-Check im Workspace abbilden oder sauber dokumentieren, welche Regel-/Property-/Konzeptformen `ask_with_context` unterstützt.

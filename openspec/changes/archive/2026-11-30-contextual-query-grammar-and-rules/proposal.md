## Why

Die neue mehrsprachige Domänenabdeckung über `biology`, `materials` und `vehicles` enthält viele Mehrwort- und Umlaut-Entitäten (z. B. `White Stork`, `VW Golf`, `Großer Tümmler`, `Chicken`), doch [`parse_question`](file:///C:/Users/jan-k/coding/logos/orchestrator/question.py) akzeptiert bisher nur leerzeichenfreie ASCII-Token und wenige englische/deutsche Muster. Zudem lehnt [`ask_with_context`](file:///C:/Users/jan-k/coding/logos/orchestrator/pipeline.py) defeasible Regelabfragen wie `Can chicken fly?` als `query_error` ab und reicht Zeit-/Orts-Parameter (`known_at`, `valid_at`, `location`) noch nicht über die MCP-Tool-Signatur durch.

## What Changes

- Erweiterung des deterministischen Frage-Parsers (`orchestrator/question.py`) auf mehrwortige, bindestrich- und umlauthaltige Entitätsnamen sowie zusätzliche deutsche und englische Ja/Nein-Muster (`Schwimmt <entity>?`, `Ist <entity> ein/eine <concept>?`, `Hat <entity> <property>?`, `Kann <entity> <verb>?` mit erweitertem DE->EN-Mapping).
- Optionales, strikt begrenztes Parsen eindeutiger Zeit-/Orts-Qualifizierer oder expliziter MCP-Parameter (`known_at`, `valid_at`, `location`) für [`ask_with_context`](file:///C:/Users/jan-k/coding/logos/m3/tools.py) und [`m3/mcp_server.py`](file:///C:/Users/jan-k/coding/logos/m3/mcp_server.py) bei voller Rückwärtskompatibilität für `ask_with_context(question)`.
- Unterstützung von `DefeasibleRule`-Abfragen in `Orchestrator.ask_with_context(...)` und `build_context_workspace(...)`, indem symbolische Regelableitungen (`rule_application`, `ab_marker`, Quellreferenzen) als nachvollziehbare abgeleitete Prämissen bzw. blockierte Default-Lücken (`unknown` statt `refuted`) im Context Workspace erfasst werden, ohne globale Fakten zu mutieren oder Ableitungen als unabhängige Evidenz zu zählen.
- Aktualisierung des Pi-Skills [`.pi/skills/context-workspace/SKILL.md`](file:///C:/Users/jan-k/coding/logos/.pi/skills/context-workspace/SKILL.md) sowie von `README.md` und `DOCS.md` auf die erweiterten Frageformen, Regelabfragen und Scope-Parameter.

## Capabilities

### New Capabilities
<!-- Keine rein neue Top-Level-Fähigkeit nötig; bestehende Specs werden gezielt erweitert. -->

### Modified Capabilities
- `contextual-evidence-workspaces`: `ask_with_context` über MCP und Pipeline unterstützt zusätzlich Mehrwort-Entitäten, defeasible Regelabfragen mit Ableitungs-/Ausnahmetrace im Context Workspace sowie optionale Zeit-/Orts-Scopes (`known_at`, `valid_at`, `location`); Pi-Skill spiegelt die erweiterten Grenzen wider.
- `evidence-aware-reasoning`: Deterministische Frage-Grammatik unterstützt mehrwortige/Unicode-Entitäten und erweiterte deutsche/englische Ja/Nein-Formen bei strikter Trennung von `parse_error`, `grounding_error` und `unknown`.

## Impact

- Betroffene Module: `orchestrator/question.py`, `orchestrator/context_workspace.py`, `orchestrator/pipeline.py`, `m3/tools.py`, `m3/mcp_server.py`.
- Betroffene Doku/Skills: `.pi/skills/context-workspace/SKILL.md`, `README.md`, `DOCS.md`.
- Tests: `orchestrator/test_query_contract.py`, `orchestrator/test_context_workspace.py`, `m3/test_mcp_server.py` sowie Parser-/Pipeline-Tests für Mehrwort-Entitäten, DE/EN-Muster, Regelableitungen und Scope-Parameter.

---
name: context-workspace
description: Beantworte eine natürlichsprachliche Wissensgraph-Frage über das Logos-MCP-Werkzeug `ask_with_context`, zeige Antwortstatus und Workspace-Referenzen und rufe gespeicherte Berichte über `context_workspace_report` ab. Verwende diesen Skill bei Fragen an den Logos-KG oder bei Anfragen nach Context Workspaces.
---

# Context Workspace Fragen über MCP

Verwende für Nutzerfragen an Logos ausschließlich die bereitgestellten MCP-Werkzeuge (`logos-kg`). Führe für diesen Ablauf **keine** eigenen Python- oder Shell-Skripte aus und behaupte keine KG-Fakten oder IDs ohne Tool-Ergebnis.

## Unterstützte Grenzen

`ask_with_context(question, known_at=None, valid_at=None, location=None)` nutzt die deterministische Frage-Pipeline (`orchestrator/question.py`) und erstellt einen reproduzierbaren Context Workspace für eindeutige KG-Properties **und** defeasible Regeln:

- Unterstützte Ja/Nein-Muster (inklusive mehrwortiger, bindestrich- und umlauthaltiger Entitäten wie `white stork`, `VW Golf`, `Großer Tümmler`, `Weißer Hai`, `Airbus A320`):
  - `Does <entity> <property>?` / `Do <entity> <property>?`
  - `Has <entity> <property>?` / `Have <entity> <property>?`
  - `Can <entity> <action>?`
  - `Is <entity> a/an <concept>?` bzw. `Is <entity> <property>?`
  - `Kann <entity> <verb>?`
  - `Fliegt <entity>?` / `Schwimmt <entity>?`
  - `Ist <entity> ein/eine/einen <concept>?` bzw. `Ist <entity> <property>?`
  - `Hat <entity> <property>?` / `Haben <entity> <property>?`
- Das Prädikat kann eindeutig auf eine KG-Property/Relation (z. B. `swims`, `flight_ability`, `electric_powertrain`, `cold_blooded`) oder eine `DefeasibleRule` (z. B. `birds_fly`, `motor_vehicles_burn_fuel`, `mammals_live_birth`) geerdet werden.
  - Bei greifender Regel wird die Ableitung als `PremiseEntry` (`kind: "derived"`, `status: "confirmed"`) dokumentiert, ohne eine unabhängige `ContextEvidence` vorzutäuschen oder globale Fakten zu mutieren.
  - Bei blockierender Ausnahme (`ab_*`, z. B. `Can chicken fly?`, `Does model_s burns_fuel?`) bleibt `truth_status: "unknown"`, `holds: null` mit erklärender `ContextGap`.
- Optionale Scope-Parameter:
  - `known_at`: ISO-8601-Zeitstempel mit Zeitzone (z. B. `"2025-01-01T00:00:00Z"`)
  - `valid_at`: `DatePoint`-Objekt (z. B. `{"value": "2020", "precision": "year"}`)
  - `location`: KG-Entity-ID oder eindeutiges Entity-Label für `located_in`-Filterung
  - Ungültige/unbekannte Orts- oder Zeitangaben schlagen geschlossen als `query_error` fehl, ohne einen Snapshot zu speichern.
- Nicht unterstützt durch `ask_with_context`: allgemeine Mehrprämissen-Fragen, beliebiger Freitext, mehrdeutige Treffer sowie reine Konzept-Taxonomiefragen ohne Property oder defeasible Regel (für reine Taxonomie-/Prädikat-Abfragen nutze das lesende MCP-Tool `query(predicate, entity)`).

## Ablauf

1. **Frage stellen:** Rufe `ask_with_context(question, known_at=..., valid_at=..., location=...)` mit der Nutzerfrage und eventuellen Scopes auf.
2. **Ergebnis prüfen:**
   - **Erfolg (`ok: true`):**
     - Zeige `truth_status` (`confirmed`, `refuted`, `unknown`, `conflicted`), `holds` (`true`, `false`, `null`), `reason` / `human_answer`.
     - Halte `unknown` strikt von `refuted` getrennt („unbekannt“ ist keine Verneinung) und verdecke `conflicted` nicht. Kennzeichne Regelableitungen (`kind: "derived"`) transparent als abgeleitete Prämisse statt unabhängiger Evidenz.
     - Gib `context_id`, `fingerprint` und die kompakte `workspace_summary` (`workspace_status`, `analysis_status`, `scope`, `entity_ids`, Prämissenanzahl, Evidenzanzahl und offene Lücken) aus.
   - **Fehler oder Klärungsbedarf (`ok: false`):**
     - Es wurde **kein** Workspace-Snapshot gespeichert (`context_id` und `fingerprint` sind `null`). Täusche keine erfolgreiche Analyse vor und erfinde keine IDs.
     - `status == "parse_error"`: Nenne die unterstützten Frageformen und bitte um Umformulierung.
     - `status == "grounding_error"`: Erkläre, welcher Begriff nicht eindeutig geerdet werden konnte, liste vorhandene `clarification`-Kandidaten (`entity_candidates`, `predicate_candidates`) auf und frage gezielt nach.
     - `status == "query_error"` oder `"storage_error"`: Gib die zurückgegebene Fehlermeldung bzw. Scope-/Relationengrenze transparent weiter (bei reinen Konzeptfragen verweise bei Bedarf auf `query(predicate, entity)`).
3. **Bericht wieder abrufen:** Wenn der Nutzer Details zum gespeicherten Snapshot verlangt (Prämissen, Quellen-IDs, Gegenbelege, offene Lücken), rufe `context_workspace_report(context_id, fingerprint)` mit den zurückgegebenen Referenzen auf.

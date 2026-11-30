## Why

Der aktuelle Knowledge Graph enthält nur kleine Pilot-Datensätze mit vielen unmigrierten Legacy-Properties, und der CLI-Einstieg von `orchestrator.knowledge_growth` extrahiert ohne Graphkontext, Grounder-Disambiguierung oder Dokumentabruf. Gleichzeitig fehlt ein durchgängiger Review- und Veröffentlichungs-Workflow für gestagte neue Entitäten, Konzepte und Properties, sodass breites, bias-armes World Knowledge und robustes Grounding (z. B. Alltagsbegriffe und mehrsprachige Aliase) bislang nicht geschlossen über die vorgesehenen Pfade aufgebaut werden können.

## What Changes

- **CLI-Wachstumspfad vervollständigen:** `orchestrator.knowledge_growth` (`main`) wird auf den vollständigen graphgestützten Extraktionspfad (`create_growth_service`-Verdrahtung mit `Grounder`, `build_kg_context` und opt-in Dokumentabruf über `--fetch-documents` / `LOGOS_ENABLE_DOCUMENT_FETCH=1`) angehoben; tatsächliche Promotions aktualisieren die Laufzeitindizes konsistent über den gemeinsamen Publisher/Build-Pfad.
- **Expliziter Review- und Übernahme-Workflow für neue Entitäten und Ontologie-Vorschläge:** Gestagte `needs_review`-Kandidaten sowie `EntityProposal`- und `OntologyProposal`-Einträge aus `candidates/` lassen sich über einen CLI-/Service-Review-Befehl inspizieren, in einem `DecisionBatch` mit `ReviewDecision` explizit freigeben und atomar über `m3.publisher` plus `m3.build` in den aktiven KG und die LanceDB-/KuzuDB-/ASP-Indizes übernehmen.
- **Breiter, bias-armer World-Knowledge-Startbestand & kanonische Migration:** Bereitstellung kuratierter, domänenübergreifender Start-Erweiterungen (Wikidata-Seed-Manifeste und/oder ausgewogene Domain-Bundles über `biology`, `materials` und `vehicles` inklusive Default- und Ausnahmefällen sowie deutscher/englischer Aliase) sowie Sicherstellung, dass bestehende Legacy-Properties über `m3.migration` in kanonische `Assertion`s überführt sind, damit `ask_with_context` und Konfliktprüfungen den vollständigen Bestand nutzen.

## Capabilities

### New Capabilities
<!-- Keine neuen Top-Level-Capabilities nötig; der Change vervollständigt die bestehenden Wachstums-, Review- und Seed-Verträge. -->

### Modified Capabilities
- `autonomous-growth-cycle`: Der CLI-Lauf von `orchestrator.knowledge_growth` nutzt denselben `Grounder`-, KG-Kontext- und opt-in Dokumentabruf-Pfad wie der Service und aktualisiert nach Übernahmen die Laufzeitindizes konsistent.
- `verified-knowledge-promotion`: Ein expliziter CLI-/Service-Review-Workflow ermöglicht die geprüfte Übernahme freigegebener `EntityProposal`-, `OntologyProposal`- und `needs_review`-Batches in aktive YAML-Dateien und Laufzeitindizes, ohne unbeaufsichtigte Schema-Promotionen zuzulassen.
- `wikidata-seed-import`: Kuratierte, domänenübergreifende Start-Seeds mit mehrsprachigen Aliasen und ausgewogener Abdeckung von Defaults und Ausnahmen erweitern das Grounding, ergänzt durch die Überführung bestehender Legacy-Properties in kanonische `Assertion`s.

## Impact

- Betroffene Module: [orchestrator/knowledge_growth.py](file:///C:/Users/jan-k/coding/logos/orchestrator/knowledge_growth.py), [m3/wikidata.py](file:///C:/Users/jan-k/coding/logos/m3/wikidata.py), [m3/migration.py](file:///C:/Users/jan-k/coding/logos/m3/migration.py), [m3/publisher.py](file:///C:/Users/jan-k/coding/logos/m3/publisher.py), [m3/build.py](file:///C:/Users/jan-k/coding/logos/m3/build.py)
- Betroffene Daten/Artefakte: `datasets/<domain>/`, `datasets/*/wikidata-seed/`, `ontology/`, `facts/`, `assertions/`, `candidates/`
- Betroffene Tests & Doku: Offline-Tests in `orchestrator/` und `m3/`, [README.md](file:///C:/Users/jan-k/coding/logos/README.md), [DOCS.md](file:///C:/Users/jan-k/coding/logos/DOCS.md)
- Keine Breaking Changes für bestehende Abfrage- und MCP-Verträge; automatische Übernahme ohne verifizierte Belege oder explizites Review bleibt weiterhin gesperrt.

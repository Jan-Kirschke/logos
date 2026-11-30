## 1. CLI- und Service-Verdrahtung vereinheitlichen

- [x] 1.1 Vereinheitliche `orchestrator.knowledge_growth.main()` auf dieselbe `Grounder`-, `build_kg_context`- und opt-in `document_loader`-Verdrahtung wie `create_growth_service()` (inklusive `--fetch-documents` zusätzlich zu `LOGOS_ENABLE_DOCUMENT_FETCH=1`); verifiziere mittels Offline-Tests mit gemocktem Search/Extractor, dass KG-Kontext, `Grounder` und die Nicht-Promotion bei bloßen Snippets aktiv greifen.
- [x] 1.2 Verbinde tatsächliche Promotions im Promoter/Wachstumsservice mit `stage_build` und `Publisher.publish(...)`, sodass neue Aussagen samt Laufzeitindizes (ASP, KuzuDB, LanceDB) atomar veröffentlicht werden und bestehende Unit-Tests über injizierbare Hooks schnell bleiben; verifiziere konsistente `published_version` und sofortige Sichtbarkeit für `Grounder`/`query_assertions`.

## 2. Review- und Freigabe-Workflow für Entitäten und Ontologie

- [x] 2.1 Ergänze einen CLI-/Service-Review-Pfad zum Auflisten offener `needs_review`-Kandidaten sowie zum Validieren und expliziten Freigeben eines `DecisionBatch` samt `ReviewDecision` (`EntityProposal`, `OntologyProposal` und abhängige Fakten); verifiziere mittels Tests, dass unbeaufsichtigte oder fehlerhafte Querreferenzen abgelehnt bleiben und nichts schreiben.
- [x] 2.2 Implementiere die atomare Veröffentlichung freigegebener `EntityProposal`- und `OntologyProposal`-Batches über `Publisher` und `stage_build` in die passenden YAML-Dateien samt Markierung übernommener Kandidaten; verifiziere durch Offline-Tests, dass neue Entitäten/Properties unmittelbar im `Grounder` und in `ask_with_context` auflösbar sind.

## 3. Breites, bias-armes Startwissen und kanonische Migration

- [x] 3.1 Ergänze ein kuratiertes, domänenübergreifendes Start-Seed- oder Domain-Erweiterungspaket über `biology`, `materials` und `vehicles` (inklusive ausgewogener Default- und Ausnahmefälle sowie deutscher/englischer Labels und Aliase) ohne Vermischung von Wikidata-Startwissen mit Peer-Review-Evidenz; verifiziere mittels `m3.wikidata` (Preview und Freigabe-Test) sowie Grounding-Abfragen auf die neuen Aliase.
- [x] 3.2 Prüfe und führe die idempotente Überführung bestehender Legacy-Properties in kanonische `Assertion`s über `m3.migration` zusammen mit anschließendem `m3.build` und `m3.verify` aus; verifiziere in Tests, dass migrierte Entitäten sowohl `query` als auch `ask_with_context` bedienen und ein zweiter Migrationslauf ein No-op bleibt.

## 4. Dokumentation und Integration

- [x] 4.1 Aktualisiere [README.md](file:///C:/Users/jan-k/coding/logos/README.md) und [DOCS.md](file:///C:/Users/jan-k/coding/logos/DOCS.md) mit den vereinheitlichten `knowledge_growth`-Flags, dem Review-Workflow für neue Entitäten/Ontologie-Vorschläge sowie dem Ablauf aus Seed/Migration/Build; verifiziere die dokumentierten Kommandos und Optionen gegen den Code.
- [x] 4.2 Führe `uv run ruff check` auf den geänderten Modulen, die vollständige Offline-Testsuite (`uv run pytest -q`) sowie `uv run python -m m3.verify` aus und dokumentiere die Ergebnisse.

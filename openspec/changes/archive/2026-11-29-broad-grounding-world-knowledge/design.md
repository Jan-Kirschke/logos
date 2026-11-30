## Context

Siehe `proposal.md` für Motivation und die Delta-Specs unter `specs/` für die Verhaltensverträge. Im aktuellen Stand existieren zwei getrennte Verdrahtungen in [orchestrator/knowledge_growth.py](file:///C:/Users/jan-k/coding/logos/orchestrator/knowledge_growth.py): `create_growth_service()` bindet `Grounder`, `build_kg_context` und optionalen Dokumentabruf (`LOGOS_ENABLE_DOCUMENT_FETCH=1`) ein, während der CLI-Einstieg `main()` den `OpenAIClaimExtractor` ohne `grounder`, ohne `context_provider` und ohne `document_loader` startet und `YamlFactPromoter` direkt in YAML schreibt, ohne einen Index-Rebuild über `m3.build` / `m3.publisher` auszulösen. Zudem sind `DecisionBatch`, `EntityProposal`, `OntologyProposal` und `ReviewDecision` zwar modelliert und validierbar, besitzen aber noch keinen Ausführungs-/CLI-Pfad zur atomaren Übernahme geprüfter Vorschläge. Schließlich liegen in `facts/` und `datasets/` weiterhin Legacy-Properties vor, die von `ask_with_context` als `unknown` gemeldet werden, solange sie nicht kanonisch migriert sind.

## Goals / Non-Goals

**Goals:**
- CLI (`orchestrator.knowledge_growth`) und Service (`create_growth_service`) über denselben graphgestützten Extraktions-, Grounding- und Dokumentabrufpfad vereinheitlichen.
- Promotions atomar mit `stage_build` + `Publisher` verbinden, damit ASP-, KuzuDB- und LanceDB-Indizes nach jeder Übernahme konsistent aktuell sind.
- Einen expliziten, auditierbaren Review-/Batch-Freigabepfad für gestagte `needs_review`-Kandidaten sowie `EntityProposal`- und `OntologyProposal`-Einträge bereitstellen.
- Kuratierte, bias-arme Startbestände (inklusive Alltags-/Domänenentitäten, Ausnahmen und deutscher/englischer Aliase) sowie idempotente Migration bestehender Legacy-Properties in kanonische `Assertion`s sicherstellen.

**Non-Goals:**
- Keine automatische Übernahme neuer Konzepte, Relationstypen, Regeln oder unbekannter Entitäten ohne explizites Review.
- Keine Aufweichung der bestehenden Sicherheits-, HTTPS-Allowlist-, STS- oder Zwei-Quellen-Gates.
- Keine unkontrollierte Web- oder Wikipedia-Volltext-Importpipeline außerhalb begrenzter, manifestierter Seeds.

## Decisions

### 1. CLI nutzt dieselbe Service-Verdrahtung wie `create_growth_service`

`orchestrator.knowledge_growth.main()` verwendet künftig eine gemeinsame Factory mit `Grounder(project_root)`, `build_kg_context` und optionalem `document_loader` (aktivierbar über `--fetch-documents` oder `LOGOS_ENABLE_DOCUMENT_FETCH=1`). Dadurch disambiguiert der Extraktor erkannte Begriffe gegen echte KG-IDs und erhält bei aktiviertem Dokumentabruf verifizierbare Passagen statt bloßer Suchsnippets.

**Alternative:** Eine eigene CLI-Verdrahtung pflegen. Verworfen, da CLI und programmatischer Pfad bereits sichtbar auseinanderliefen.

### 2. Atomare Publikation und Index-Rebuild statt losem YAML-Schreiben

Wenn ein Wachstumslauf (`dry_run=False`) oder eine freigegebene Review-Entscheidung aktive YAML-Dateien ändert, arbeitet der Promoter auf einer temporären Kopie des Quellbaums, validiert mit `load_kg` sowie `stage_build` (ASP, KuzuDB, LanceDB) und veröffentlicht anschließend atomar über `Publisher.publish(...)`.

**Alternative:** Weiterhin direkt in die Produktiv-YAML-Dateien schreiben und auf manuelles `m3.build` hoffen. Verworfen, da sonst Such-/Grounding-Indizes veraltet bleiben und Baseline-Konflikte im Publisher entstehen.

### 3. Expliziter Review-Einstieg auf Basis von `DecisionBatch` und `ReviewDecision`

Für gestagte `needs_review`-Kandidaten, `EntityProposal`s und `OntologyProposal`s wird ein expliziter Review-Subcommand bzw. ein schlankes CLI-Interface (z. B. `review list` / `review approve`) ergänzt, das `DecisionBatchService` nutzt, vor der Veröffentlichung alle Querreferenzen (`validate_dependencies`, `validate_assertions`) prüft und freigegebene Entitäten, Konzepte, Properties sowie abhängige Fakten gemeinsam in `datasets/<domain>/` oder Kern-YAML über den Publisher schreibt.

**Alternative:** Neue Entitäten und Properties automatisch vom LLM-Output direkt in `ontology/` und `facts/` übernehmen. Verworfen, da dies den kuratierten Schema-Vertrag und die Bias-/Halluzinationskontrolle bricht.

### 4. Breites, bias-armes Grounding über kuratierte Seeds, Aliase und Legacy-Migration

Für breiteres World Knowledge werden (a) bestehende Legacy-Properties über `m3.migration --apply --confirm` in kanonische `Assertion`s überführt und (b) kuratierte Seed-Manifeste/Domain-Bundles über die konfigurierten Domänen (`biology`, `materials`, `vehicles`) gepflegt, die jeweils Default-Fälle, dokumentierte Ausnahmen (z. B. flugunfähige Vögel, lebende gebärende Reptilien, flüssiges Metall, elektrische/schienenlose Fahrzeuge) und mehrsprachige Aliase (DE/EN) enthalten. Neue Seed-Items durchlaufen strikt `m3.wikidata` (Preview → `--approve` → `Publisher` → `m3.build`).

**Alternative:** Ungefiltertes Bulk-Scraping externer KGs. Verworfen, da dadurch ungeprüfte Aussagen, Domain-Bias und ID-Kollisionen entstehen.

## Risks / Trade-offs

- **Höhere Laufzeit nach Promotions durch `stage_build` (inkl. LanceDB-Embeddings)** → `--skip-vectors` bleibt für schnelle Tests intern/optional nutzbar; veröffentlichte Produktivstände bauen vollständige Indizes, damit Grounding aktuell bleibt.
- **Bestehende Tests könnten `YamlFactPromoter` direkt ohne vollständigen Build erwarten** → Publisher-/Index-Hooks über injizierbare Callbacks (wie in `m3.wikidata.import_seed`) testbar halten, sodass bestehende Unit-Tests schnell und offline bleiben.
- **Konflikte bei paralleler manueller YAML-Bearbeitung** → Klare Fehlermeldung durch `Publisher`-Baseline-Prüfung und Wiederherstellung über `m3.publisher --recover` dokumentieren.
- **Unterschiedliche Qualität bei mehrsprachigen Aliasen** → Aliase nur kuratiert in Seeds/Entities aufnehmen; Disambiguierung bleibt typisiert im `Grounder`.

## Migration Plan

1. CLI-Service-Verdrahtung in `orchestrator/knowledge_growth.py` vereinheitlichen (`Grounder`, `context_provider`, opt-in `document_loader`) und mit Offline-Mocks testen.
2. Atomaren Publisher-/Build-Pfad für Promotions und den expliziten `DecisionBatch`/`ReviewDecision`-Freigabepfad ergänzen und testen.
3. Bestehende Legacy-Properties über `m3.migration` prüfen/überführen sowie ein ausgewogenes, mehrsprachiges Start-Seed-/Domain-Bundle-Set validieren und Indizes mit `m3.build` + `m3.verify` prüfen.
4. Dokumentation (`README.md`, `DOCS.md`) aktualisieren und vollständige Offline-Testsuite ausführen.

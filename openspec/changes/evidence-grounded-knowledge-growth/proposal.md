## Why

Logos soll aus wissenschaftlichen Publikationen einen sich selbst erweiternden, belegbaren Wissensgraphen aufbauen und dessen bisherigen Stand als Kontext für weitere Extraktion nutzen. Der aktuelle Prototyp verbindet diese Schritte noch nicht zuverlässig: Wikidata ist nur im Benchmark referenziert, Aussagen sind überwiegend boolesch, alte Schreibpfade umgehen die Kandidatenprüfung und das LNN modelliert keine zeitliche Wissenshistorie.

## What Changes

- Führt ein gemeinsames Aussagemodell für Subjekt, Relation, typisiertes Objekt, Bedingungen, Belege sowie getrennte Gültigkeits- und Wissenszeit ein. Neue Entitäten unter bestehenden Typen sind möglich; neue Konzepte, Relationstypen und Regeln benötigen eine explizite Freigabe.
- Importiert einen begrenzten, ausdrücklich freigegebenen Wikidata-Startbestand mit stabilen externen IDs, Referenzen, Qualifiern und reproduzierbarem Importmanifest. Wikidata ist Herkunft und Identitätsanker, kein unfehlbarer Wahrheitsbeweis.
- Verbindet Literaturrecherche, zugänglichen Publikationstext, begrenzten KG-Kontext, LLM-Extraktion und anschließende Identitätsauflösung. Scholar-Snippets dienen der Entdeckung, nicht allein der automatischen Übernahme.
- Vereinheitlicht sämtliche automatischen Übernahmen hinter Kandidatenablage, überprüften Belegstellen, Quellenprüfung und Konfliktprüfung gegen aktive Aussagen und andere Kandidaten. Entfernt produktive Mock-Erkennung und ungeprüfte Legacy-Direktschreibpfade; vorhandene synthetische Quellen werden nachvollziehbar zur Prüfung ausgesondert.
- **BREAKING:** Unterscheidet bestätigte, widerlegte, unbekannte und widersprüchliche Aussagen. Fehlende Ableitung ist kein negatives Weltwissen; `holds` ist für unbekannte und widersprüchliche Ergebnisse `null`. Ein blockierter Default allein beweist nicht dessen Negation.
- **BREAKING:** Fragebeantwortung verändert standardmäßig kein Wissen mehr. Explizit angeforderte Recherche verwendet denselben kontrollierten Wachstumspfad wie Crawler und Curiosity-Lauf.
- Schließt den begrenzten Wachstumszyklus: graphbasierte Rechercheauswahl, idempotente Übernahme, konsistente Veröffentlichung von YAML und Laufzeitindizes sowie Verwendung des neuen Standes im nächsten Durchlauf.
- Belässt das LNN als optionales, versionsgebundenes Plausibilitäts-/Priorisierungssignal. Herkunft, Revisionen und zeitliche Abfragen funktionieren ohne neuronales Training; behauptete oder künstlich gesetzte LNN-Bestätigungen entfallen.

## Capabilities

### New Capabilities

- `versioned-knowledge-claims`: Typisierte, kontextbezogene Aussagen mit überprüfbarer Herkunft und revisionsfähiger zweiachsiger Zeitsemantik.
- `wikidata-seed-import`: Begrenzter, reproduzierbarer und ausdrücklich freigegebener Import eines Wikidata-Teilgraphen.
- `graph-grounded-extraction`: Extraktion belegter Kandidaten aus Publikationstext und relevantem Graphkontext einschließlich neuer Entitätskandidaten.
- `verified-knowledge-promotion`: Ein gemeinsamer, konservativer Freigabepfad für neue Fakten, Entitäten, Konflikte und Revisionen.
- `evidence-aware-reasoning`: Explizites Nichtwissen und Konflikte in Abfragen, Antworten und Traces; klar begrenzte Rolle des LNN.
- `autonomous-growth-cycle`: Budgetierter, wiederholbarer Recherche-/Übernahmezyklus mit konsistenter Veröffentlichung und messbarer Rückkopplung.

### Modified Capabilities

Keine. Unter `openspec/specs/` liegen noch keine fachlichen Hauptspezifikationen. Die vorhandenen Changes zu graphgestütztem Grounding und dessen Benchmarks werden wiederverwendet; ihre Grounding-Policy wird nicht geändert.

## Non-Goals

- Vollständiger Wikidata-Import, Web-Scale, parallele verteilte Schreiber oder ein dauerhaft laufender Agentendienst.
- Automatische Freigabe neuer Ontologien, logischer Regeln oder kausaler Gesetzmäßigkeiten.
- Ein universeller PDF-/Paywall-Crawler, eine neue Graphdatenbank oder ein Framework für beliebige Quellenanbieter.
- Training eines zeitlichen LNN, allgemeines neuronales Logiklernen oder der Ersatz von Clingo. Diese Experimente folgen erst auf belastbare historische Daten und getrennte Evaluation.

## Impact

Betroffen sind `m3/schema.py`, Loader, Materializer, Build, Quellenbewertung und MCP-Tools; Grounding-Aufrufer; Kandidaten-/Wachstumscode, Agent, Crawler, Curiosity und Antwort-/Trace-Modelle; LNN-Datensatz, Cache-/Versionsbezug; Dashboard-Auswertung, Fixtures, Tests, `growth.yaml`, `README.md` und `DOCS.md`. Bestehende YAML-Daten und Kandidaten benötigen eine verlustfreie, wiederholbare Migration mit Bericht und Rücknahmeweg.

Das erste Abnahmebeispiel verwendet die vorhandene Biologie-Domäne mit eingefrorenen Wikidata- und Publikationsfixtures. Diese Pilotannahme begrenzt die Evaluation, nicht das Datenmodell. Bestehende Python-Abhängigkeiten und lokale YAML-/KuzuDB-/LanceDB-Strukturen bleiben die Basis; Live-Abfragen sind ausdrücklich opt-in. Der Change plant einen lokalen Single-Writer-Prototyp, keine nachgewiesene Million-Fakten-Skalierung.

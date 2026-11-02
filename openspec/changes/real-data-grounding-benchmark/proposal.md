## Why

Die graphgestützte Grounding-Baseline wurde bislang nur mit kleinen Fixtures und dem bestehenden Smoke-Test geprüft. Ein reproduzierbarer, quellennachweisbarer Benchmark für echte biologische Namen und Taxonomie fehlt; ohne ihn lässt sich nicht messen, ob Graphkontext falsche Groundings reduziert oder nur zusätzliche Abstentionen erzeugt.

## What Changes

- Führt einen offline ausführbaren Benchmark mit versionierten, manuell geprüften Biologie-Fällen und Quellenangaben ein.
- Vergleicht Grounding ohne Graphkontext mit Grounding unter Graphkontext; berichtet Treffer, Fehler, Abstentionen und Kandidatenmetriken getrennt.
- Erzeugt einen maschinenlesbaren Ergebnisbericht und eine kompakte Fehlerliste, ohne Laufzeit-KG oder Grounding-Policy zu verändern.
- Verankert Namen und Taxonomie-Referenzen an Wikidata-Items; bestehende wissenschaftlich belegte Biologie-Regeln im lokalen KG bleiben unverändert.

## Capabilities

### New Capabilities
- `grounding-benchmark`: Reproduzierbarer, quellennachweisbarer Offline-Benchmark zum Vergleich der kontextfreien und graphgestützten Grounding-Entscheidungen.

### Modified Capabilities

## Impact

Betroffen sind ein neues Benchmark-Runner-/Datenverzeichnis und Tests für dessen Auswertung. Wiederverwendet werden `Grounder`, das lokale Biologie-KG und die bereits installierten Python-Abhängigkeiten. Keine Laufzeit-Netzwerkzugriffe, neuen Dependencies oder Änderungen an Clingo und Produktions-Grounding.

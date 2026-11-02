## Why

Der Grounding-Pilot wurde bislang nur mit biologischen Namen und Taxonomie ausgewertet; seine Übertragbarkeit ist daher offen. Das vorhandene Material-KG zu chemischen Elementen bietet eine unabhängige Domäne mit anderen Defaults, Properties und Ausnahmen, an der sich dieselbe Evaluation prüfen lässt.

## What Changes

- Ergänzt einen eingefrorenen Materialkunde-Pilot mit mindestens 50 Fällen und mindestens 20 Wikidata-Items, beschränkt auf das vorhandene Element-/Chemie-KG.
- Führt pro Fall neben externen Item-Referenzen lokale wissenschaftliche Quellen-IDs aus dem KG mit und validiert/berichtet diese Provenienz.
- Macht Report-Grenzen und CLI-Beschreibung domänenneutral und dokumentiert den reproduzierbaren Materialkunde-Aufruf.
- Wertet Grounding weiterhin gepaart ohne und mit Graphkontext aus; ändert weder Produktions-Grounding noch KG-Regeln oder Fakten.

## Capabilities

### New Capabilities
- `materials-grounding-validation`: Offline, quellennachweisbare Replikation der Grounding-Evaluation an chemischen Elementen und den vorhandenen Materialregeln.

### Modified Capabilities

## Impact

Betroffen sind `m1/grounding_benchmark.py`, dessen Tests, neue Daten unter `benchmarks/grounding/materials/` und die Benchmark-Dokumentation. Wiederverwendet werden der vorhandene Evaluator, `datasets/materials/*.yaml` und die bereits installierten Abhängigkeiten. Keine Netzwerkabfragen zur Laufzeit und keine Änderungen am Produktions-KG oder Grounder.
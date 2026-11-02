# Grounding-Benchmarks

Die Piloten vergleichen dieselben Fälle ohne Kontext mit lokalem Graphkontext. Die Wikidata-QIDs belegen externe Items und werden beim Benchmarklauf nicht abgerufen. Gold-Ziele sind IDs des lokalen KG; bei materialbezogenen Sachregeln werden lokale wissenschaftliche Quellen-IDs zusätzlich pro Fall ausgewiesen. Die Evaluation prüft Knoten-Grounding, nicht die Wahrheit einer Clingo-Schlussfolgerung.

## Biologie

Der eingefrorene Pilot enthält 50 manuell kuratierte Fälle und 29 Wikidata-Items. Er prüft u. a. Taxonomiepfade, Label-Kollisionen, fehlende Evidenz und erwartete Abstentionen.

```bash
uv run python -m m1.grounding_benchmark
```

Der Standard-Report liegt unter `build/grounding_benchmark/`.

## Materialkunde: chemische Elemente

Der zweite Pilot enthält 50 Fälle zu 28 Element-Items aus `datasets/materials/`: Labels und Symbole, die vorhandenen Default-Regeln, explizite Ausnahmen sowie Property-/Abstentionskontrollen. Die Domäne ist damit ausdrücklich ein Chemie-/Element-Pilot, keine repräsentative Werkstoffwissenschaft. `kg_source_refs` verweist auf vorhandene wissenschaftliche Quellen im lokalen KG.

```bash
uv run python -m m1.grounding_benchmark \
  --dataset benchmarks/grounding/materials \
  --output-dir build/grounding_benchmark/materials
```

Die Ausgabepfade bleiben getrennt, damit ein Lauf den jeweils anderen Report nicht überschreibt. Für Optionen:

```bash
uv run python -m m1.grounding_benchmark --help
```

## Voraussetzungen und Reports

Der lokale LanceDB-Index muss vorhanden sein und zum geladenen KG passen. Falls er fehlt, baue ihn mit `uv run python -m m3.build`. Der Benchmark setzt Hugging-Face-Offline-Modus; für semantische Kandidaten muss das FastEmbed-Modell lokal gecacht sein, sonst bricht der Lauf ab, statt es herunterzuladen.

JSON enthält Konfiguration, Modell-/KG-/Index-Referenzen, Metriken samt Nennern, beide Entscheidungen je Fall, Kandidaten, Graph-Evidenz, Wikidata-Referenzen, lokale Quellen-IDs und domänenspezifische Grenzen. CSV enthält eine Zeile je Fall und Policy. Falsche Groundings und verfehlte Gold-Treffer stehen sortiert im JSON-Fehlerbereich.

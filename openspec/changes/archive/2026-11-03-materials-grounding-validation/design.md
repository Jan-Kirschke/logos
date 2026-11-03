## Context

Der vorhandene Runner validiert lokale Kontext-/Gold-IDs und Wikidata-QID-URLs, aber keine lokalen Quellen-IDs pro Fall. Die Evaluation selbst ist bereits domänenneutral; CLI-Beschreibung und bekannte Grenzen sind noch auf Biologie zugeschnitten. Das Material-KG umfasst 28 Elemente, zwei Default-Regeln und lokale Quellen wie `crc_handbook_chemistry`.

## Goals / Non-Goals

**Goals:**
- Den vorhandenen gepaarten Evaluator ohne zweite Grounding-Implementierung für das Element-/Chemie-KG verwenden.
- Externe Item-Identität und interne wissenschaftliche Belegquelle getrennt pro Fall mitführen.
- Die Auswertung klar als kleinen Chemie-/Element-Pilot kennzeichnen.

**Non-Goals:**
- Neue Elemente, Properties, Quellen oder Regeln in das Produktions-KG aufnehmen.
- Die Grounding-Policy oder Defeasible-/Clingo-Semantik ändern.
- Behaupten, dass 50 Fälle die Werkstoffwissenschaft oder chemische Grounding-Aufgaben repräsentieren.

## Decisions

1. **Lokale Quellen als zusätzliche Fallreferenz.** Fälle dürfen `kg_source_refs` als Liste vorhandener `KnowledgeGraph.sources`-IDs führen. `load_dataset()` validiert diese Liste; die Entscheidung und CSV-Zeile behalten sie. Wikidata-QID/URL bleibt die externe Referenz für die Identität des Elements. Ein separates Quellenmodell oder externe URLs pro Quelle ist nicht nötig.

2. **Bestehenden Dataset-Vertrag erweitern, nicht duplizieren.** Das Material-JSONL nutzt dieselben Pflichtfelder und denselben gepaarten Evaluator. Mindestens 50 Fälle referenzieren mindestens 20 verschiedene Element-Items; Kontext- und Gold-IDs müssen im geladenen KG existieren. Regel-/Property-Fälle führen passende lokale Quellen-IDs mit. Das Manifest benennt den engeren Umfang als chemische Elemente.

3. **Grounding-Knoten statt Sachschluss annotieren.** Ein Fall mit Gold-Ziel `metals_solid_at_room_temp` fragt nach der Identität dieser Regel. Ob die Regel für ein Element ausgenommen ist, wird nicht als Grounding-Abstention umetikettiert; die Benchmark wertet weder Clingo-Ausgabe noch Wahrheitsstatus aus.

4. **Reports für mehrere Datasets domänenneutral halten.** Gemeinsame Limitationen werden allgemein formuliert; die jeweilige Manifestbeschreibung benennt die Domäne. Der Materiallauf schreibt explizit nach `build/grounding_benchmark/materials/`, sodass der Biologie-Report nicht überschrieben wird. Der CLI-Text und die README dokumentieren beide Aufrufe.

## Risks / Trade-offs

- **Nur 28 lokale Elemente und zwei Default-Regeln** → Fälle variieren Oberflächen und Kontexte, bleiben aber als Pilot markiert; keine statistische Generalisierung behaupten.
- **Externe QIDs belegen vor allem Item-Identität, lokale Quellen die Regeln/Properties** → beide Referenzarten pro Fall getrennt ausweisen und niemals als austauschbar behandeln.
- **Der Index enthält mehrere Domänen** → dieselbe Produktionssuche bleibt unverändert; Index-Hash und KG-Hash werden im Report festgehalten.

## Migration Plan

Keine Migration und kein KG-Rebuild. Das Dataset wird nach vollständiger Validierung mit dem bestehenden lokalen Index ausgewertet; ein eigener Ausgabepfad hält Resultate getrennt. Ein Rollback entfernt nur Material-Benchmarkdaten, zusätzliche Provenienzfelder im Evaluator und Dokumentation.
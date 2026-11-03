## 1. Provenienz und Validierung

- [x] 1.1 Erweitere die Fallvalidierung um optionale lokale `kg_source_refs`; prüfe vorhandene und unbekannte Quellen-IDs mit fallbezogenen Tests.
- [x] 1.2 Erhalte lokale Quellen-IDs neben Wikidata-Referenzen in JSON und CSV; verifiziere beide Ausgabeformate mit einer Test-Fallzeile.

## 2. Materialkunde-Korpus

- [x] 2.1 Erstelle ein eingefrorenes JSONL mit mindestens 50 manuell geprüften Elementfällen und mindestens 20 unterschiedlichen Wikidata-QIDs; decke exakte Labels, Regel- und Property-Ziele, Ausnahmen sowie erwartete Abstentionen ab.
- [x] 2.2 Verknüpfe alle Kontexte und Gold-Ziele mit lokalen KG-IDs und die fachlich belegten Regel-/Property-Fälle mit lokalen Quellen-IDs; prüfe Manifestzahlen, Provenienz und den vollständigen Korpus offline gegen `load_kg()`.

## 3. Domänenneutraler Lauf und Auswertung

- [x] 3.1 Mache CLI-Beschreibung und Report-Limitationen domänenneutral und dokumentiere den Material-Aufruf mit getrenntem Ausgabepfad; verifiziere `--help` und die dokumentierten Pfade.
- [x] 3.2 Führe den Materialpilot offline aus, prüfe JSON/CSV und Fehlerfälle samt Nennern, danach `uv run pytest -q` und `openspec validate "materials-grounding-validation" --strict`; halte Pilotgrenzen im Report fest.
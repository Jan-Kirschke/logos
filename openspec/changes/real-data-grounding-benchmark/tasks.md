## 1. Real-Daten-Korpus

- [x] 1.1 Lege Manifest und JSONL-Fälle mit mindestens 50 manuell geprüften Biologie-Beispielen, mindestens 20 unterschiedlichen Wikidata-Items und den geforderten Evidenz-/Abstentionsfällen an; prüfe Fallzahl und Provenienz mit einem kleinen Validierungstest.
- [x] 1.2 Verknüpfe jeden Benchmark-Kontext und jedes Gold-Ziel ausschließlich mit existierenden lokalen Biologie-KG-IDs; verifiziere den vollständigen Korpus gegen `load_kg()` ohne Netzwerkzugriff.

## 2. Evaluation

- [x] 2.1 Implementiere Dataset-Validierung mit fallbezogenen Fehlermeldungen für fehlende Felder, ungültige Quellen und unbekannte KG-IDs; verifiziere gültige und fehlerhafte JSONL-Fixtures.
- [x] 2.2 Werte jeden Fall gepaart ohne und mit Graphkontext aus und berechne Grounding-Fehler, korrekte Abstentionen, Präzision, Abdeckung und Candidate Recall@k mit expliziten Nennern; verifiziere Gold-Treffer, falsches Grounding und Abstention mit Tests.
- [x] 2.3 Erzeuge nach vollständig erfolgreicher Validierung deterministische Fallentscheidungen samt Quellen, Graph-Evidenz und Kandidaten; verifiziere JSON-/CSV-Ausgabe, CSV-Escaping und dass Fehler keinen vollständigen Report hinterlassen.

## 3. Ausführung und Regression

- [x] 3.1 Ergänze den dokumentierten Offline-Aufruf und verständliche Meldungen für fehlenden KG-/Vektorindex; verifiziere den Aufruf über `--help` sowie den Fehlerfall bei fehlendem Index.
- [x] 3.2 Führe den Biologie-Benchmark aus, prüfe die erzeugten Reports und die aufgeschlüsselten Fehler, danach `uv run pytest -q`; dokumentiere die Pilotmetriken und bekannte Grenzen im Report.

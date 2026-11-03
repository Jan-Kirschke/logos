## Context

Siehe `proposal.md` für Motivation und `specs/grounding-benchmark/spec.md` für den Verhaltensvertrag. Das Projekt lädt biologische Konzepte und Entitäten aus `datasets/biology/*.yaml`; `Grounder.ground()` unterstützt bereits optionalen Kontext. Der lokale Knotenraum verwendet interne IDs, daher muss der Benchmark diese IDs getrennt von externen Taxonomie-Referenzen führen.

## Goals / Non-Goals

**Goals:**
- Ein kleines, fest versioniertes und offline ausführbares Real-Daten-Set gegen den lokalen Biologie-KG evaluieren.
- Den Effekt des optionalen Graphkontexts isoliert gegenüber demselben kontextfreien Grounder messen.
- Fehler und Abstentionen samt Provenienz pro Fall sichtbar machen.

**Non-Goals:**
- Wikidata zur Laufzeit abfragen oder den Produktions-KG automatisch importieren.
- Eine neue Grounding-Policy, Clingo-Logik, GNN-Auswertung oder Trainingspipeline einführen.
- Vollständige Abdeckung der Taxonomie oder automatische Gold-Label-Erzeugung beanspruchen.

## Decisions

1. **Eingefrorene JSONL-Fälle statt Live-API.** Ein versioniertes JSONL-Dataset enthält pro Fall Query-Oberfläche, optionale Kontext-KG-IDs samt Typ, erwartete Ziel-ID (oder erwartete Abstention) sowie Wikidata-QIDs und Item-URLs als Quellenhinweise. Ein Manifest hält Version, Abrufdatum und Datensatzumfang fest. JSONL ist mit der Standardbibliothek lesbar und lässt sich zeilenweise prüfen; ein Live-SPARQL-Lauf wäre langsamer und bei Änderungen nicht reproduzierbar.

2. **Mindestens 50 geprüfte Fälle aus der bestehenden Biologie-Domäne.** Die Fälle decken eindeutige Treffer, Label-Kollisionen, Taxonomie-/Instanzpfade, fehlende und gleichwertige Evidenz sowie erwartete Abstentionen ab; sie beziehen sich auf mindestens 20 unterschiedliche externe Items. Der lokale KG bleibt die tatsächlich evaluierte Struktur. Wikidata-QIDs belegen externe Namen/Taxonomie-Referenzen, ersetzen nicht die manuelle Gold-Prüfung. Die vorhandenen wissenschaftlichen Quellen und Regeln werden nicht verändert.

3. **Gepaarter Vergleich über die bestehende Grounder-Schnittstelle.** Für jeden Fall wird dieselbe Query einmal ohne `context` und einmal mit den im Fall angegebenen Kontextknoten ausgeführt. So wird nur der Graphkontext variiert; zusätzliche künstliche „Lance-only“- oder Lexikon-only-Modi würden eine zweite Implementierung der Produktionspolicy erfordern und gehören nicht in diesen ersten Versuch.

4. **Ein Evaluator, zwei Ausgabedateien.** JSON enthält Manifest, Konfiguration, aggregierte Kennzahlen und alle Entscheidungen samt Graph-Evidenz/Kandidaten. CSV enthält eine Zeile pro Fall und Policy; darin stehen Gold, Entscheidung, Klassifikation, Scores und Quellen kompakt serialisiert. Kennzahlen weisen Nenner aus: Präzision nur über ausgegebene Groundings, Abdeckung über positive Fälle, korrekte Abstention separat und Candidate Recall@k über positive Fälle.

5. **Offline und ohne zusätzliche Abhängigkeit.** Die Prüfung liest ausschließlich statische Dateien und den lokal gebauten KG-/LanceDB-Index. Netzwerkabfragen sind ausgeschlossen. Benötigte Knoten oder ein Index, der für die Fälle fehlt, führen vor dem Schreiben eines vollständigen Reports zu einem konkreten Validierungsfehler.

## Risks / Trade-offs

- **Wikidata ist veränderlich und nicht die fachliche Gold-Wahrheit** → QIDs, Abrufdatum und geprüfte lokale Ziel-IDs einfrieren; fachliche Gold-Labels manuell gegen die angegebene Quelle prüfen.
- **50 Fälle reichen nicht für allgemeine Aussagen über biologische Grounding-Qualität** → Ergebnisse explizit als Pilot ausweisen; neue Fälle erst nach gezielter Fehleranalyse ergänzen.
- **Der vorhandene KG deckt nicht alle externen Items ab** → Benchmark-Fälle auf lokale IDs beschränken und fehlende Abdeckung als Validierungs-/Coverage-Lücke melden, nicht stillschweigend überspringen.

## Migration Plan

Keine Migration. Benchmark-Daten und Reports liegen getrennt vom Produktions-KG; die Ausführung verändert weder YAML-Wissensdaten noch den Grounder. Für einen Rollback können Runner, Testdaten und Dokumentation entfernt werden.

# graph-grounding Specification

## Purpose

Diese Fähigkeit ordnet natürlichsprachliche Begriffe Knowledge-Graph-Knoten zu und nutzt vorhandenen, typisierten Graphkontext, um Mehrdeutigkeiten sicherer aufzulösen als durch Ähnlichkeit allein.

## Requirements

### Requirement: Kontextgestütztes Grounding

Wenn ein Aufrufer Graphkontext bereitstellt, SHALL das System semantische Kandidaten anhand kompatibler, typisierter KG-Beziehungen bewerten. Relationstyp und Richtung SHALL berücksichtigt werden; ein strukturell gestützter Kandidat SHALL gegenüber einem semantisch ähnlichen, aber nicht gestützten Kandidaten bevorzugt werden.

#### Scenario: Graphkontext disambiguiert einen Begriff
- **WHEN** mehrere semantische Kandidaten die Konfidenzschwelle erreichen und der bereitgestellte Kontext genau einen Kandidaten über vorhandene typisierte KG-Beziehungen stützt
- **THEN** gibt das System diesen Kandidaten als Grounding zurück und erhält die Graph-Evidenz für die Diagnose

#### Scenario: Kein Kontext wurde bereitgestellt
- **WHEN** ein Aufrufer ohne Graphkontext groundet
- **THEN** verwendet das System weiterhin Lexikon- und LanceDB-Suche gemäß der bisherigen Grounding-Policy

### Requirement: Mehrdeutigkeit sicher behandeln

Das System SHALL bei kontextgestütztem Grounding ungegrounded zurückkehren, wenn keine strukturelle Evidenz eine Auswahl trägt oder die Evidenz mehrere Kandidaten gleich gut stützt. Es SHALL fehlende Kanten nicht als Gegenbeweis behandeln und daraus keine negative Aussage ableiten.

#### Scenario: Graphkontext entscheidet nicht zwischen Kandidaten
- **WHEN** mehrere Kandidaten gleich gut gestützt sind oder keiner durch vorhandene Graph-Evidenz gestützt wird
- **THEN** ist `symbol_id` nicht gesetzt und die Kandidaten werden im Ergebnis zur Klärung zurückgegeben

#### Scenario: Eine Beziehung fehlt im offenen Knowledge Graph
- **WHEN** zwischen Kontext und Kandidat keine passende Kante vorhanden ist
- **THEN** wertet das System die fehlende Kante weder als falsche Beziehung noch als Beweis gegen den Kandidaten

### Requirement: Grounding-Entscheidung nachvollziehbar machen

Das System SHALL bei einem graphgestützten Grounding die zur Auswahl verwendete typisierte Graph-Evidenz im Grounding-Ergebnis oder im zugehörigen Pipeline-Trace bereitstellen. Ein ungegroundetes Ergebnis SHALL seine verbliebenen Kandidaten behalten.

#### Scenario: Graphgestützter Treffer wird protokolliert
- **WHEN** ein Kandidat anhand von Graphkontext ausgewählt wird
- **THEN** enthält das Ergebnis die zur Auswahl verwendete Evidenz, einschließlich der beteiligten Relationstypen

#### Scenario: Grounding bleibt mehrdeutig
- **WHEN** das System wegen uneindeutiger Graph-Evidenz ungegrounded zurückkehrt
- **THEN** enthält das Ergebnis die relevanten Kandidaten und ihre semantischen Scores, soweit verfügbar

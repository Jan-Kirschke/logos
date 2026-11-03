# materials-grounding-validation Specification

## Purpose

Diese Fähigkeit prüft die Übertragbarkeit der gepaarten Grounding-Evaluation auf das lokale Chemie-/Element-KG und erhält dabei sowohl externe Item-Referenzen als auch die wissenschaftlichen Quellen des lokalen Wissens.

## Requirements

### Requirement: Quellennachweisbarer Materialkunde-Pilot

Der Benchmark SHALL ein eingefrorenes, offline auswertbares Materialkunde-Dataset mit mindestens 50 manuell geprüften Fällen und mindestens 20 unterschiedlichen Wikidata-Items bereitstellen. Jeder Fall SHALL Surface, lokalen Kontext, Gold-KG-Knoten oder erwartete Abstention sowie überprüfbare Wikidata-QID-/Item-URL-Referenzen enthalten. Lokale KG-Quellen-IDs SHALL zusätzlich angegeben werden, wenn sie das fachliche Gold-Ziel belegen.

#### Scenario: Materialfall erhält externe und lokale Provenienz
- **WHEN** ein gültiger Elementfall mit Wikidata-Item und vorhandener lokaler Quellen-ID ausgewertet wird
- **THEN** bleiben beide Provenienzarten im JSON- und CSV-Ergebnis erhalten, ohne eine Laufzeitabfrage auszuführen

#### Scenario: Materialfall referenziert unbekannte lokale Quelle
- **WHEN** ein Fall eine nicht vorhandene lokale KG-Quellen-ID referenziert
- **THEN** schlägt die Validierung mit Fall-ID und Feld fehl, bevor ein Report geschrieben wird

### Requirement: Grounding-Ziel bleibt vom Fachurteil getrennt

Das Gold-Ziel SHALL den gemeinten KG-Knoten bezeichnen, nicht die Wahrheit einer defeasible Regel oder deren Schlussfolgerung. Ausnahmen im KG SHALL daher nicht automatisch als erwartete Grounding-Abstention annotiert werden. Der Bericht SHALL die begrenzte Domäne als chemische Elemente und nicht als vollständige Werkstoffwissenschaft ausweisen.

#### Scenario: Defeasible Materialregel wird ge-groundet
- **WHEN** ein Materialfall die lokale Regel für einen passenden Prädikat-Surface als Gold-Ziel angibt
- **THEN** wird die Knotenidentität bewertet, ohne die Regel auf das konkrete Element anzuwenden oder deren Schlussfolgerung als wahr zu bewerten

#### Scenario: Ausnahmefall im Element-KG
- **WHEN** ein Fall ein Element referenziert, das im lokalen KG als Ausnahme zu einer Default-Regel markiert ist
- **THEN** wird die annotierte Grounding-Ziel-ID separat von der Default-Ausnahme erhalten und ausgewertet

### Requirement: Gepaarte domänenneutrale Evaluation

Der Benchmark SHALL dieselben Materialfälle mit und ohne Graphkontext über die bestehende Evaluation auswerten. JSON und CSV SHALL beide Provenienzarten, Metriken mit Nennern, Kandidaten und Graph-Evidenz enthalten. Ein fehlender Index, ein ungültiger Datensatz oder eine ungültige lokale Quellenreferenz SHALL vor einem vollständigen Report zum Abbruch führen; der Lauf SHALL keine Netzwerkabfrage ausführen.

#### Scenario: Materialpilot wird offline ausgeführt
- **WHEN** der lokale Material-KG- und Vektorindex vorhanden und der Korpus vollständig gültig ist
- **THEN** entstehen getrennte JSON-/CSV-Reports für den Materialpilot mit gepaarten Policy-Entscheidungen und ohne Live-Quellenabruf

#### Scenario: Materialpilot scheitert vor vollständiger Auswertung
- **WHEN** ein Materialfall oder benötigter Index nicht vollständig validiert werden kann
- **THEN** wird ein konkreter Fehler gemeldet und kein neuer vollständiger Report erzeugt

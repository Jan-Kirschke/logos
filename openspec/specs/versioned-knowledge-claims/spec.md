# versioned-knowledge-claims Specification

## Purpose

Diese Fähigkeit bewahrt wissenschaftliche Aussagen als identifizierbare, kontextbezogene und belegbare Wissenseinträge. Sie trennt die zeitliche Gültigkeit einer Aussage von der Historie ihrer Aufnahme und Bewertung durch Logos.

## Requirements

### Requirement: Typisierte Aussagen und Bedingungen

Das System SHALL Aussagen mit Subjekt-ID, Relation-ID, typisiertem Objekt, expliziter Polarität und strukturierten Bedingungen speichern. Es SHALL mindestens boolesche Eigenschaften, Beziehungen zu anderen Entitäten und Zahlenwerte mit Einheiten unterstützen. Relationstypen SHALL zulässige Subjekt-/Objekttypen und die für Konflikte relevante Ein- oder Mehrwertigkeit festlegen. Nicht unterstützte Bedingungen oder Typen SHALL erhalten bleiben und eine automatische Übernahme verhindern, statt beim Normalisieren zu verschwinden.

#### Scenario: Beziehung zwischen zwei Entitäten
- **WHEN** eine Publikation eine Beziehung zwischen zwei identifizierten Entitäten unter einem vorhandenen Relationstyp belegt
- **THEN** bleibt das zweite Argument als Entitätsreferenz erhalten und wird nicht zu einer booleschen Eigenschaft umgeschrieben

#### Scenario: Bedingter Messwert
- **WHEN** eine Publikation einen Messwert mit Einheit unter einer bestimmten Temperatur nennt
- **THEN** speichert das System Wert, Einheit und Temperatur getrennt und beantwortet damit keine unbegrenzt gültige Aussage ohne diese Bedingung

#### Scenario: Ungültiger Relationstyp
- **WHEN** das Objekt nicht zum freigegebenen Relationstyp passt
- **THEN** bleibt der Vorschlag mit einem nachvollziehbaren Validierungsgrund außerhalb des aktiven Wissens

### Requirement: Belegte Typzuordnungen erhalten

Das System SHALL mehrere explizit belegte Typzuordnungen einer Entität erhalten können. Eine zusätzliche Typzuordnung SHALL eine bisherige nicht stillschweigend überschreiben. Bestehende Datensätze mit genau einem Typ SHALL weiterhin lesbar sein; unvereinbare Zuordnungen SHALL zur Prüfung markiert werden.

#### Scenario: Zusätzlicher kompatibler Typ
- **WHEN** eine eindeutig identifizierte Entität einen weiteren belegten kompatiblen Typ erhält
- **THEN** bleiben beide Typzuordnungen im Graphen und im Grounding-Kontext verfügbar

### Requirement: Stabile Identität von Aussagen

Das System SHALL inhaltlich gleiche normalisierte Aussagen unabhängig von ihren Belegen stabil identifizieren. Identität SHALL auf aufgelösten Entitäten, Relation, Objekt, Polarität, Bedingungen und bekanntem Gültigkeitsbezug beruhen. Neue Belege SHALL eine bestehende Aussage ergänzen; gegenteilige Aussagen SHALL unterscheidbar bleiben und gemeinsam auf Konflikte geprüft werden können.

#### Scenario: Zweite Publikation zur gleichen Aussage
- **WHEN** eine weitere Publikation dieselbe normalisierte Aussage belegt
- **THEN** ergänzt das System deren Evidenz, ohne einen zweiten gleichbedeutenden aktiven Wissenseintrag anzulegen

#### Scenario: Unterschiedliche Bedingungen
- **WHEN** zwei ansonsten gleiche Aussagen verschiedene ausdrücklich genannte Versuchsbedingungen besitzen
- **THEN** bleiben sie getrennt identifizierbar und werden nicht allein aufgrund gleicher Entitäten zusammengeführt

### Requirement: Herkunft statt selbst erzeugter Evidenz

Das System SHALL Publikationsbelege, freigegebene Startdaten, manuell kuratiertes Wissen und abgeleitete Aussagen unterscheidbar kennzeichnen. Belege SHALL auf konkrete Quellenversionen und überprüfbare Textstellen beziehungsweise externe Statements verweisen. Ableitungen SHALL ihre Prämissen referenzieren; Graphkopien und Ableitungen SHALL keine zusätzlichen unabhängigen Publikationsbelege erzeugen.

#### Scenario: Gleicher Beleg über mehrere Wege
- **WHEN** ein Paper unmittelbar und über ein Wikidata-Statement dieselbe Aussage unterstützt
- **THEN** bleibt es ein gemeinsamer Evidenzursprung und zählt nicht als zwei unabhängige Publikationen

#### Scenario: Abgeleitete Aussage
- **WHEN** Logos eine Aussage aus bestehenden Prämissen ableitet
- **THEN** kennzeichnet es sie als Ableitung mit Prämissenreferenzen und nicht als neu beobachtetes Forschungsergebnis

### Requirement: Getrennte Gültigkeits- und Wissenszeit

Das System SHALL den angegebenen Gültigkeitszeitraum einer Aussage getrennt von Aufnahmezeit, Bewertungsrevisionen, Publikationsdatum und Abrufzeit speichern. Fehlender Zeitbezug SHALL ausdrücklich als unbekannt erhalten bleiben und SHALL weder auf das Publikationsdatum noch auf unbegrenzte Gültigkeit gesetzt werden. Bekannte offene Intervallgrenzen und ausdrücklich zeitunabhängige Aussagen SHALL von unbekannter Gültigkeit unterscheidbar sein.

#### Scenario: Später erkannte frühere Gültigkeit
- **WHEN** Logos im Jahr 2026 einen Beleg für eine ausschließlich im Jahr 2020 gültige Aussage aufnimmt
- **THEN** unterscheidet es den Gültigkeitszeitraum 2020 vom Wissensstand ab 2026

#### Scenario: Publikation ohne Gültigkeitsangabe
- **WHEN** ein Paper ein Veröffentlichungsdatum, aber keinen Gültigkeitszeitraum der extrahierten Aussage enthält
- **THEN** bleibt die Aussage zeitlich unspezifiziert und wird nicht allein deshalb als seit dem Veröffentlichungsdatum gültig eingestuft

### Requirement: Nachvollziehbare Revisionen

Das System SHALL Annahme, Ersetzung und Rücknahme einer Aussage mit Zeitpunkt, Grund und zugrunde liegenden Belegen beziehungsweise Freigaben nachvollziehbar erhalten. Eine Revision SHALL frühere Aussagen und Entscheidungen nicht löschen. Historische Sichten SHALL sowohl den damaligen Wissensstand als auch einen ausdrücklich angefragten Gültigkeitszeitpunkt berücksichtigen können.

#### Scenario: Korrektur einer früheren Einschätzung
- **WHEN** eine bisher akzeptierte Aussage nach Prüfung ersetzt wird
- **THEN** zeigt die aktuelle Sicht die neue Entscheidung und eine Abfrage des früheren Wissensstands weiterhin die damalige Entscheidung samt damaliger Belege

#### Scenario: Zurückgezogene Quelle
- **WHEN** der Rückzug einer Quelle verifiziert und verarbeitet wird
- **THEN** bleibt ihre Historie sichtbar, während sie nicht mehr als gültige Unterstützung für aktuelle automatische Freigaben zählt

### Requirement: Verlustfreie Bestandsmigration

Das System SHALL bestehende boolesche Aussagen, Quellenreferenzen, Ausnahmen und Kandidaten wiederholbar in das neue Modell überführen, ohne vorhandene Nachweise oder ursprüngliche IDs zu verlieren. Es SHALL einen Bericht über übernommene, unklare und zur Prüfung ausgesonderte Datensätze liefern. Synthetisch erzeugte Quellenmetadaten SHALL nicht nachträglich als verifizierte Publikationsdaten behandelt werden.

#### Scenario: Bestehende positive und negative Eigenschaft
- **WHEN** ein Bestandsdatensatz positive und negative Property-Assertions enthält
- **THEN** erhält die Migration deren Polarität und Quellen und meldet vorhandene Konflikte statt eine Seite stillschweigend zu entfernen

#### Scenario: Synthetische Altquelle
- **WHEN** ein Eintrag nur durch automatisch erfundene Publikationsmetadaten gestützt ist
- **THEN** bewahrt die Migration den Originaldatensatz zur Prüfung, entzieht ihm aber die Berechtigung zur automatischen Bestätigung

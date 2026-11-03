# grounding-benchmark Specification

## Purpose

Diese Fähigkeit misst reproduzierbar, ob typisierter Graphkontext Grounding-Entscheidungen für reale Biologie-Begriffe verbessert, ohne ungelöste Fälle als Treffer auszugeben.

## Requirements

### Requirement: Quellennachweisbarer Benchmark-Datensatz

Der Benchmark SHALL versionierte, manuell geprüfte Biologie-Fälle mit realen Namen und lokalen KG-Referenzen enthalten. Jeder Fall SHALL die Query-Oberfläche, optionalen Kontext, erwarteten KG-Knoten oder erwartete Abstention sowie mindestens eine überprüfbare öffentliche Quellenreferenz (Wikidata-QID und Item-URL) enthalten. Die Quellen SHALL offline ausgewertet werden; ein Benchmark-Lauf SHALL keine Netzwerkabfrage ausführen.

#### Scenario: Fall mit realer Taxonomie wird geladen
- **WHEN** ein gültiger Benchmark-Fall mit Quellenreferenz und existierenden lokalen KG-Knoten geladen wird
- **THEN** bleibt seine Provenienz im Evaluierungsergebnis erhalten und seine Referenz wird nicht live abgerufen

#### Scenario: Unvollständige oder veraltete Referenz
- **WHEN** ein Fall eine unbekannte KG-ID, ein ungültiges Quellenformat oder notwendige Gold-Labels vermissen lässt
- **THEN** schlägt die Validierung mit Fall-ID und konkretem Feld fehl, statt den Fall stillschweigend auszulassen

### Requirement: Vergleich von Grounding-Policies

Der Benchmark SHALL dieselben Fälle mit und ohne den bereitgestellten Graphkontext auswerten. Er SHALL Groundings, falsche Groundings und korrekte Abstentionen getrennt zählen und für positive Gold-Fälle die Kandidatenabdeckung bis k ausweisen. Er SHALL Präzision und Abdeckung mit ihren Nennern berichten, damit Abstentionen nicht als korrekte Treffer gezählt werden.

#### Scenario: Graphkontext korrigiert eine Mehrdeutigkeit
- **WHEN** die kontextfreie Policy einen falschen Knoten auswählt und die graphgestützte Policy den Gold-Knoten auswählt
- **THEN** weist der Vergleich beide Einzelentscheidungen und die Änderung als Verbesserung aus

#### Scenario: Kein Gold-Treffer ist durch Evidenz gestützt
- **WHEN** der korrekte Gold-Knoten nicht strukturell gestützt wird oder die Graph-Evidenz gleichwertig bleibt
- **THEN** wird eine Abstention als Abstention ausgewertet und ein falscher ausgewählter Knoten als Fehler, nicht als Erfolg

### Requirement: Reproduzierbare Ergebnis- und Fehlerberichte

Der Benchmark SHALL für denselben Datensatz, denselben KG-/Vektorindex und dieselbe Grounder-Konfiguration deterministische Fallentscheidungen liefern. Er SHALL einen JSON-Gesamtbericht, eine CSV-Datei mit Fallentscheidungen und eine nach Fehlertyp geordnete Fehlerliste erzeugen. Jeder Bericht SHALL Datensatzversion, Modell-/Indexreferenz, Konfiguration und Auswertungszeitpunkt enthalten.

#### Scenario: Bericht nach erfolgreichem Lauf
- **WHEN** der Benchmark vollständig ausgeführt wird
- **THEN** enthalten JSON und CSV Kennzahlen, Policy-Ergebnisse, Quellenreferenzen und pro Fall Gold- und Ist-Entscheidung

#### Scenario: Nicht reproduzierbare oder unvollständige Eingabe
- **WHEN** Datensatz, KG oder benötigter Vektorindex nicht verfügbar oder nicht vollständig validierbar ist
- **THEN** bricht der Lauf mit einem klaren Fehler ab und erzeugt keinen als vollständig markierten Ergebnisbericht

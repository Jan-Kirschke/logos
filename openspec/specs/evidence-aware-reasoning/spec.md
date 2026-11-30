# evidence-aware-reasoning Specification

## Purpose

Diese Fähigkeit beantwortet Fragen anhand expliziter Unterstützung, Gegenbelege und nachvollziehbarer Schlussfolgerungen. Sie macht Nichtwissen und Widersprüche sichtbar und verhindert, dass neuronale Plausibilität als wissenschaftlicher Beweis ausgegeben wird.

## Requirements

### Requirement: Vier unterscheidbare Erkenntniszustände

Abfragen SHALL bestätigte, widerlegte, unbekannte und widersprüchliche Aussagen unterscheiden. Eine fehlende positive Ableitung SHALL allein keine Widerlegung darstellen. Positive und negative Unterstützung im gleichen Kontext SHALL als Konflikt sichtbar bleiben, statt ausschließlich über Gewichte eine Seite zu verbergen. Ein blockierter Default SHALL ohne zusätzliche negative Unterstützung keinen negativen Fakt erzeugen.

#### Scenario: Weder positive noch negative Unterstützung
- **WHEN** zu einer bekannten Entität und Relation keine passende positive oder negative Unterstützung vorliegt
- **THEN** ist das Ergebnis unbekannt und nicht widerlegt

#### Scenario: Expliziter negativer Beleg
- **WHEN** gültige negative Unterstützung und keine unaufgelöste positive Gegenunterstützung vorliegen
- **THEN** ist das Ergebnis widerlegt und nennt den negativen Beleg oder die explizite negative Ableitung

#### Scenario: Beide Seiten unterstützt
- **WHEN** passende positive und negative Aussagen ungelöst nebeneinanderstehen
- **THEN** ist das Ergebnis widersprüchlich und zeigt beide Evidenzseiten

#### Scenario: Ausnahme blockiert einen Default
- **WHEN** eine Ausnahme die Anwendung einer Default-Regel verhindert, aber keine explizite Negation vorhanden ist
- **THEN** wird die positive Schlussfolgerung nicht gezogen und die Frage bleibt unbekannt statt automatisch negativ

### Requirement: Konsistenter Abfragevertrag

Strukturierte Abfragen und Frageantworten SHALL einen expliziten Wahrheitsstatus sowie Begründung und Herkunft ausgeben. Das bestehende Feld `holds` SHALL bei bestätigt `true`, bei widerlegt `false` und bei unbekannt oder widersprüchlich `null` enthalten. Abfragen mit mehreren Prämissen SHALL zusätzlich den verwendeten Context Workspace, dessen Prämissenstatus und offene Lücken ausweisen können. Nicht geparste oder nicht identifizierte Fragen SHALL getrennt von einer erfolgreich identifizierten, aber unbekannten Aussage erkennbar sein. Listenabfragen SHALL nicht passende oder fehlende Treffer nicht als negative Fakten ausgeben.

#### Scenario: Unbekanntes Wissen im Dashboard oder MCP-Ergebnis
- **WHEN** eine erfolgreich identifizierte Aussage unbekannt ist
- **THEN** geben alle Abfrageoberflächen den unbekannten Status und `holds=null` aus, ohne ihn in Text oder Auswertung zu einem Nein umzuwandeln

#### Scenario: Nicht identifizierbare Entität
- **WHEN** die gemeinte Entität nicht eindeutig aufgelöst werden kann
- **THEN** nennt das Ergebnis den Grounding-Fehler und behauptet weder eine Widerlegung noch einen faktischen Konflikt

#### Scenario: Mehrprämissenfrage mit offener Lücke
- **WHEN** eine Antwort von mehreren Prämissen abhängt und mindestens eine davon unbekannt bleibt
- **THEN** weist der Antwortvertrag die offene Kontextlücke aus, statt sie als bestätigte Gesamtanalyse zu verbergen

### Requirement: Kontext- und zeitbezogene Auswertung

Strukturierte Abfragen SHALL Relation, optionales typisiertes Objekt, Bedingungen, gewünschten Wissensstand und optionalen Gültigkeitszeitpunkt berücksichtigen können. Mehrprämissenfragen SHALL einen getrennten Context Workspace mit relevanten Entitäten, Prämissen, Quellen, Gegenbelegen und offenen Lücken verwenden können. Der Standard SHALL den neuesten veröffentlichten Wissensstand verwenden. Zeitlich oder fachlich eingeschränkte Belege SHALL keine weitergehende Aussage ohne passende Einschränkungen bestätigen; unbekannte Gültigkeit SHALL bei einer ausdrücklich zeitbezogenen Frage nicht als passende Gültigkeit gelten.

#### Scenario: Historischer Wissensstand
- **WHEN** eine Aussage nachträglich korrigiert wurde und eine Abfrage einen Wissensstand vor der Korrektur anfordert
- **THEN** erhält der Aufrufer die damalige Bewertung und nicht rückwirkend die heutige

#### Scenario: Fehlender Zeitbeleg
- **WHEN** eine Frage ausdrücklich nach Gültigkeit im Jahr 2020 fragt und nur zeitlich unspezifizierte Belege vorliegen
- **THEN** wird keine Bestätigung für 2020 behauptet und die fehlende zeitliche Einordnung ist sichtbar

#### Scenario: Regionale und zeitliche Kontextgrenzen
- **WHEN** eine Mehrprämissenfrage Zeitraum und Region einschränkt
- **THEN** werden nicht passende Aussagen ausgeschlossen oder als unsicher markiert und nicht stillschweigend verallgemeinert

### Requirement: Ableitungen behalten ihren Geltungsbereich

Symbolische Ableitungen SHALL ihre verwendeten Regeln, Prämissen und deren Kontext erhalten. Wissenschaftliche Bestätigung SHALL nicht allein aus Widerspruchsfreiheit mit dem Graphen folgen. Nicht unterstützte relationale oder qualifizierte Schlussfolgerungen SHALL als nicht ableitbar ausgewiesen und nicht durch Weglassen ihrer Argumente oder Bedingungen vereinfacht werden.

#### Scenario: Direkter relationaler Fakt ohne passende Schlussregel
- **WHEN** eine akzeptierte Beziehung zwischen zwei Entitäten vorliegt, aber keine Regel für weitere Schlussfolgerungen existiert
- **THEN** ist die direkte Beziehung abfragbar, ohne automatisch zusätzliche allgemeine Regeln oder Beziehungen zu erzeugen

#### Scenario: Zurückgenommene Prämisse
- **WHEN** die letzte gültige Unterstützung einer Prämisse entfällt
- **THEN** bleiben davon abhängige aktuelle Schlussfolgerungen nicht ohne erneute Prüfung als bestätigt bestehen

#### Scenario: Unterschiedliche gleichwertige symbolische Modelle
- **WHEN** gleichwertige zulässige symbolische Modelle verschiedene Antworten liefern und kein eindeutig bestätigter Sachverhalt vorliegt
- **THEN** wird keine zufällig ausgewählte Modellantwort als Bestätigung ausgegeben und die fehlende eindeutige Ableitung ist erkennbar

### Requirement: LNN als optionales versionsgebundenes Signal

Ein LNN-Ergebnis SHALL als Plausibilitäts- oder Recherchepriorisierungssignal mit Bezug zum verwendeten KG-/Modellstand ausgegeben werden. Es SHALL weder Fakten freigeben noch Konflikte, Nichtwissen oder symbolische Ableitungsgrenzen überstimmen. Fehlende oder zum KG-Stand unpassende Modelle SHALL als nicht verfügbar erkennbar sein. Nach einer Übernahme SHALL keine künstliche LNN-Zustimmung eingesetzt werden.

#### Scenario: Modell passt nicht zum neuen Graphstand
- **WHEN** der KG aktualisiert wurde und kein dazu passendes LNN verfügbar ist
- **THEN** funktioniert die belegbasierte Antwort ohne LNN und weist dessen Signal als nicht verfügbar aus

#### Scenario: Neuronale Sicherheit bei fehlendem Beleg
- **WHEN** das LNN hohe Plausibilität meldet, aber keine gültige Unterstützung existiert
- **THEN** bleibt der Erkenntnisstatus unbekannt und es wird keine Bestätigung daraus erzeugt

### Requirement: Keine falschen Trainings- und Evaluationslabels

Trainings- und Evaluationsdaten SHALL unbekannte und widersprüchliche Aussagen von expliziten Negativen unterscheiden. Ein reiner Overfit-Test SHALL nicht als Nachweis allgemeiner Logikfähigkeit, zeitlicher Modellierung oder kalibrierter Unsicherheit ausgewiesen werden. Die zeitlichen Abfrage- und Revisionsfunktionen dieses Changes SHALL ohne LNN-Training funktionieren.

#### Scenario: Unbekannte Aussage im Datensatz
- **WHEN** für ein Entitäts-/Relationspaar lediglich keine positive Ableitung existiert
- **THEN** wird dieses Paar nicht allein deshalb als gesichert negatives Weltwissen in einen binären Trainingsdatensatz aufgenommen

### Requirement: Mehrsprachige und mehrwortige Fragegrammatik

Der deterministische Frage-Parser SHALL neben einzelnen ASCII-IDs auch mehrwortige, bindestrich- und umlauthaltige Entitätsbezeichnungen (z. B. `White Stork`, `VW Golf`, `Großer Tümmler`, `Airbus A320`) in unterstützten englischen und deutschen Ja/Nein-Fragen deterministisch zerlegen. Er SHALL erweiterte deutsche Muster (`Kann <entity> <verb>?`, `Fliegt <entity>?`, `Schwimmt <entity>?`, `Ist <entity> ein/eine <concept>?`, `Hat <entity> <property>?`) sowie konsistente DE->EN-Verb- und Prädikat-Normalisierung ohne LLM-Aufruf abdecken. Fragen außerhalb der unterstützten Muster oder mit mehrdeutiger Zerlegung SHALL weiterhin als `parse_error` beziehungsweise `UnrecognizedPremise` erkennbar bleiben, ohne Token stillschweigend zu verwerfen.

#### Scenario: Mehrwortige und umlauthaltige Entität wird deterministisch geparst
- **WHEN** ein Nutzer `"Can white stork fly?"`, `"Fliegt Weißer Hai?"` oder `"Does VW Golf electric_powertrain?"` stellt
- **THEN** extrahiert der Parser die vollständige Entitäts-Surface (`white stork`, `Weißer Hai`, `VW Golf`) samt passendem Prädikat für den `Grounder`, ohne auf einen externen LLM-Aufruf angewiesen zu sein

#### Scenario: Deutsche Ja/Nein-Muster werden auf bekannte Prädikat-Surfaces normiert
- **WHEN** ein Nutzer `"Schwimmt pingu?"`, `"Ist chicken_hen ein bird?"` oder `"Hat pingu swims?"` fragt
- **THEN** normiert der Parser die Frage deterministisch auf die passende englische Prädikat-Surface beziehungsweise das passende Konzept/Property

#### Scenario: Ungültige Eingabe bleibt erkennbar
- **WHEN** eine Freitext- oder Mehrprämissen-Frage außerhalb der unterstützten Muster gestellt wird
- **THEN** liefert der Parser keinen Ersatz-Treffer und die Pipeline meldet `parse_error` ohne Snapshot-Speicherung

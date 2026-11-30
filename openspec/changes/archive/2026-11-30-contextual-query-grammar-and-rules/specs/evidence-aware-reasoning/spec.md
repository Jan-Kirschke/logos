## ADDED Requirements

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

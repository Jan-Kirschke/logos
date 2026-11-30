# wikidata-seed-import Specification

## Purpose

Diese Fähigkeit stellt einen begrenzten Wikidata-Teilgraphen als nachvollziehbaren Startbestand bereit. Sie bewahrt externe Identität und Statement-Kontext, ohne Wikidata pauschal als wissenschaftlich bewiesene Wahrheit zu behandeln.

## Requirements

### Requirement: Ausdrücklich begrenzter Import

Das System SHALL einen Import auf ausdrücklich konfigurierte Domäne, Ausgangsitems, Relationstypen sowie Höchstzahlen für Items und Statements begrenzen. Der Standardlauf SHALL eine Vorschau ohne Änderung des aktiven KG sein. Eine Übernahme SHALL eine ausdrückliche Freigabe des ausgewählten Importstands voraussetzen; ein offener Recherchemodus SHALL diese Grenze nicht aufheben.

#### Scenario: Vorschau eines Teilgraphen
- **WHEN** ein Benutzer einen Wikidata-Import mit Ausgangsitems und Limits ohne Übernahmefreigabe startet
- **THEN** erhält er einen Bericht über vorgesehenen Umfang und nicht unterstützte Daten, während aktiver KG und Laufzeitindizes unverändert bleiben

#### Scenario: Importlimit erreicht
- **WHEN** die konfigurierte Höchstzahl erreicht ist
- **THEN** beendet das System die Erweiterung des Teilgraphen und weist den begrenzten Umfang aus, statt unbeschränkt Nachbarknoten abzurufen

### Requirement: Externe Identität erhalten

Das System SHALL Q- und P-Identitäten sowie die Zuordnung zu lokalen IDs dauerhaft bewahren. Labels und Aliase SHALL als Suchhilfen dienen, nicht als alleiniger Identitätsbeweis. Die Zuordnung zu lokalen Konzepten, Entitäten und Relationstypen SHALL auf überprüften Mappings beruhen; mehrdeutige Zuordnungen SHALL zur Prüfung zurückgestellt werden.

#### Scenario: Gleiches Label für unterschiedliche Items
- **WHEN** zwei Wikidata-Items dasselbe Label tragen
- **THEN** bleiben ihre Identitäten getrennt und werden nicht anhand des Labels zusammengeführt

#### Scenario: Bereits verknüpftes Item
- **WHEN** ein Item mit bereits bekannter externer Identität erneut importiert wird
- **THEN** verwendet das System die bestehende lokale Identität, auch wenn sich das Label geändert hat

### Requirement: Statement-Semantik und Herkunft bewahren

Das System SHALL bei importierten Statements deren externe Statement-ID, Referenzen, Rang, Qualifier, Quellrevision und Abrufzeit erhalten. Unterstützte zeitliche Qualifier SHALL in die getrennte Gültigkeitssemantik eingehen. Unbekannte Werte, fehlende Werte, veraltete Ränge oder nicht unterstützte Qualifier SHALL nicht zu gewöhnlichen positiven oder negativen Fakten vereinfacht werden.

#### Scenario: Zeitlich begrenztes Statement
- **WHEN** ein Statement Start- und Endzeit als Qualifier enthält
- **THEN** bleibt seine Übernahme auf diesen Gültigkeitsbezug beschränkt und übernimmt die Abrufzeit nicht als Gültigkeitsbeginn

#### Scenario: Nicht unterstützter Qualifier
- **WHEN** ein Statement eine im lokalen Modell nicht unterstützte Bedingung enthält
- **THEN** bleibt der vollständige externe Kontext im Importnachweis erhalten und das Statement wird nicht automatisch aktiviert

### Requirement: Startbestand getrennt von Publikationsevidenz

Das System SHALL ausdrücklich freigegebene Importaussagen als Wikidata-Startwissen mit Freigabenachweis kennzeichnen. Es SHALL weder Peer Review noch wissenschaftliche Bestätigung allein aus der Wikidata-Herkunft ableiten. Widersprüche zum bestehenden aktiven KG SHALL die betroffenen Aussagen zur Prüfung zurückstellen, auch wenn der Importbatch freigegeben wurde.

#### Scenario: Freigegebene Identitäts- und Typinformationen
- **WHEN** ein Benutzer einen geprüften, konfliktfreien Teilgraphen freigibt
- **THEN** stehen dessen unterstützte Identitäten und Typinformationen als gekennzeichnetes Startwissen für Grounding bereit

#### Scenario: Widerspruch zum aktiven Wissen
- **WHEN** eine importierte Aussage vorhandenes Wissen im gleichen Kontext und Gültigkeitsbereich widerspricht
- **THEN** bleibt der Konflikt sichtbar und ersetzt keine bestehende Aussage allein aufgrund des Imports

### Requirement: Reproduzierbarer und idempotenter Import

Das System SHALL ein Manifest mit Auswahl, Limits, Mappingversion, Quellrevisionen, Abrufzeit und Inhaltsprüfsummen bereitstellen. Ein gespeicherter Importstand SHALL offline reproduzierbar sein. Die erneute Übernahme desselben Stands SHALL keine doppelten Entitäten, Aussagen oder Belege erzeugen; geänderte externe Statements SHALL als neue überprüfbare Revisionen erscheinen.

#### Scenario: Offline-Wiederholung
- **WHEN** der Import mit einem eingefrorenen Quellsnapshot und dessen Manifest wiederholt wird
- **THEN** entstehen dieselben lokalen Zuordnungen und normalisierten Aussagen ohne Netzwerkzugriff

#### Scenario: Wiederholte Übernahme
- **WHEN** derselbe freigegebene Snapshot zweimal übernommen wird
- **THEN** bleibt die Zahl aktiver Entitäten und Aussagen beim zweiten Lauf unverändert

### Requirement: Domänenübergreifende Startbestände und kanonische Überführung

Um ein breites, bias-armes Grounding aufzubauen, SHALL das System kuratierte, reproduzierbare Startbestände (über geprüfte Wikidata-Seed-Manifeste oder ausgewogene Domain-Bundles) über mehrere Domänen (`biology`, `materials`, `vehicles`) unterstützen, die neben typischen Default-Fällen ausdrücklich Ausnahmen, Kontrastfälle und mehrsprachige Labels/Aliase abdecken. Bestehende Legacy-Properties (`hasProperty`/`lacksProperty`) SHALL über den bestehenden Migrationspfad idempotent in kanonische `Assertion`s überführbar sein, sodass sowohl defeasible Abfragen als auch evidenzbasierte Abfragen und Context Workspaces denselben vollständigen Wissensstand nutzen. Die Herkunftskennzeichnung von Wikidata-Startwissen getrennt von wissenschaftlicher Publikationsevidenz SHALL dabei unverändert bleiben.

#### Scenario: Mehrsprachiges und ausgewogenes Grounding nach Seed-Übernahme
- **WHEN** ein kuratierter Startbestand mit Alltags- und Domänenentitäten inklusive deutscher und englischer Aliase freigegeben und gebaut wird
- **THEN** lösen Grounder und `ask_with_context` Anfragen auf diese Entitäten und ihre Aliase eindeutig auf, ohne dass Ausnahmen durch Default-Regeln verdeckt werden

#### Scenario: Kanonische Überführung von Legacy-Properties
- **WHEN** die Migration auf bestehende YAML-Entitäten mit Legacy-Properties angewendet und die Indizes neu gebaut werden
- **THEN** stehen die migrierten Fakten als kanonische `Assertion`s mit Quellenreferenz für `query_assertions` und `ask_with_context` bereit und ein zweiter Migrationslauf bleibt ein No-op

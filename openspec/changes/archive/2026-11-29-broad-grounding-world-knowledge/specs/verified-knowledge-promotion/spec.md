## MODIFIED Requirements

### Requirement: Kontrollierte Entitäts- und Ontologieerweiterung

Neue Entitäten SHALL zusammen mit abhängigen Fakten automatisch übernommen werden können, wenn ihre Identität eindeutig, ihre Typzuordnung belegt und ihre verwendeten Typen und Relationen freigegeben sind. Neue Konzepte, Relationstypen, Regeln oder bisher unbekannte Entitäten ohne automatisch auflösbare Zuordnung SHALL unabhängig vom Evidenz-Score eine explizite Freigabe benötigen und als prüfbare `needs_review`-Kandidaten oder `EntityProposal`-/`OntologyProposal`-Vorschläge im Staging verbleiben. Das System SHALL einen expliziten Review- und Freigabepfad bereitstellen, über den offene Vorschläge inspiziert, in einem `DecisionBatch` mit `ReviewDecision` bestätigt und atomar über den gemeinsamen Publisher einschließlich Index-Rebuild veröffentlicht werden können. Alle Referenzen SHALL vor Veröffentlichung vollständig auflösbar sein.

#### Scenario: Neue Entität mit freigegebenem Typ
- **WHEN** ein qualifizierter Fakt eine eindeutig identifizierte neue Entität mit belegter Zuordnung zu einem vorhandenen Typ benötigt
- **THEN** werden Entität und Fakt gemeinsam validiert und veröffentlicht oder beide bleiben außerhalb des aktiven KG

#### Scenario: Neue Relation ohne Freigabe
- **WHEN** ein Kandidat einen unbekannten Relationstyp benötigt
- **THEN** bleibt er mit der benötigten Ontologieänderung zur Prüfung zurückgestellt und erzeugt keine kaputte aktive Referenz

#### Scenario: Explizite Review-Freigabe eines Entitäts- oder Ontologievorschlags
- **WHEN** ein Prüfer einen gestagten `DecisionBatch` mit neuen Entitäten, Konzepten oder Properties über den Review-Pfad ausdrücklich freigibt
- **THEN** validiert das System sämtliche Querreferenzen, veröffentlicht die Änderungen atomar in die passenden YAML-Zieldateien samt Laufzeitindizes und markiert die einbezogenen Kandidaten als übernommen

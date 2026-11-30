## ADDED Requirements

### Requirement: Graphgestützte CLI-Ausführung

Der CLI-Einstieg von `orchestrator.knowledge_growth` SHALL denselben graphgestützten Extraktions-, Grounding- und Verifikationspfad wie der Growth-Service nutzen. Er SHALL begrenzten KG-Kontext bereitstellen, den `Grounder` zur Disambiguierung bekannter Entitäten und Relationen einbinden und optionalen Dokumentabruf über ein explizites Flag oder die bestehende Umgebungsvariable (`LOGOS_ENABLE_DOCUMENT_FETCH=1`) unterstützen. Bei deaktiviertem Dokumentabruf oder fehlendem Volltext SHALL kein Suchsnippet als verifizierter Übernahmebeleg gewertet werden.

#### Scenario: CLI-Lauf nutzt Graphkontext und Grounder
- **WHEN** `orchestrator.knowledge_growth` über die CLI mit `--dry-run` gestartet wird
- **THEN** erhält der Extraktor begrenzten KG-Kontext aus dem veröffentlichten Wissensstand sowie den `Grounder`, ohne den aktiven KG zu verändern

#### Scenario: CLI-Lauf mit aktiviertem Dokumentabruf
- **WHEN** `orchestrator.knowledge_growth` mit aktiviertem Open-Access-Dokumentabruf gestartet wird
- **THEN** werden abgerufene Dokumente über die bestehenden Sicherheitsgrenzen geladen, ihre Passagen hashesicher zugeordnet und erst danach gegen die Promotionspolitik bewertet

## MODIFIED Requirements

### Requirement: Konsistente Veröffentlichung

Ein übernommener Änderungsbatch SHALL Quellen, Entitäten, Aussagen, Revisionen und dazu passende Laufzeitindizes (ASP, KuzuDB und LanceDB) konsistent veröffentlichen. Nach tatsächlichen Promotions durch einen Wachstumslauf oder eine freigegebene Review-Übernahme SHALL der gemeinsame Publisher- und Build-Pfad die Laufzeitindizes mit demselben YAML-Fingerprint aktualisieren. Leser SHALL niemals einen gemischten Stand aus alten und neuen Daten erhalten. Bei einer laufenden oder unterbrochenen Veröffentlichung SHALL entweder der letzte vollständige Stand verfügbar bleiben oder ein ausdrücklicher vorübergehender Nichtverfügbarkeitsstatus erscheinen. Ein fehlgeschlagener Batch SHALL keine teilweise übernommene Wissensänderung hinterlassen.

#### Scenario: Indexaufbau schlägt fehl
- **WHEN** ein Batch fachlich validiert ist, aber ein notwendiger Laufzeitindex nicht erfolgreich gebaut werden kann
- **THEN** bleibt der letzte vollständige Wissensstand maßgeblich und die Kandidaten werden nicht als übernommen gemeldet

#### Scenario: Unterbrechung während Veröffentlichung
- **WHEN** der Prozess während der Veröffentlichung abbricht
- **THEN** wird vor weiteren Abfragen oder Übernahmen der letzte konsistente Stand wiederhergestellt oder die Veröffentlichung nachvollziehbar abgeschlossen

#### Scenario: Promotion aktualisiert Such- und Abfrageindizes
- **WHEN** ein Wachstumslauf mindestens einen Kandidaten übernimmt
- **THEN** werden die aktiven YAML-Dateien und die zugehörigen Laufzeitindizes gemeinsam veröffentlicht, sodass anschließende Grounding- und MCP-Abfragen den neuen Stand sehen

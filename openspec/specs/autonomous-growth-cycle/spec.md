# autonomous-growth-cycle Specification

## Purpose

Diese Fähigkeit verbindet Recherche, graphgestützte Extraktion, geprüfte Übernahme und die folgende Recherche zu einem begrenzten wiederholbaren Wachstumszyklus. Sie schützt den veröffentlichten Wissensstand vor Teilupdates und macht den tatsächlichen Zuwachs messbar.

## Requirements

### Requirement: Recherche aus dem aktuellen Wissensstand

Das System SHALL sowohl ausdrücklich vorgegebene Themen als auch begrenzte Rechercheaufträge aus dem aktuellen KG unterstützen. Graphbasierte Auswahl SHALL vorhandene Entitäten und freigegebene Relationen, offene Kandidaten, Konflikte, bisherige Rechercheversuche und ausstehende Incentive-Aufgaben berücksichtigen. Neue akzeptierte Entitäten und Aussagen SHALL im folgenden Lauf neue relevante Recherche ermöglichen. Reward-Signale SHALL nur Rechercheprioritäten beeinflussen und keine Aussagen über Widerlegung, Wahrheit oder Vollständigkeit des gesamten Wissens begründen. Fehlende Kanten und niedrige LNN-Unsicherheit SHALL ebenfalls keine solchen Aussagen begründen.

#### Scenario: Zweiter Lauf verwendet den Wissenszuwachs
- **WHEN** ein erster Lauf eine neue Entität und eine belegte Beziehung veröffentlicht hat
- **THEN** kann der zweite Lauf diese Entität als Ausgangspunkt und die neue Beziehung als gekennzeichneten Extraktionskontext verwenden

#### Scenario: Kein LNN installiert
- **WHEN** ein Wachstumslauf ohne neuronales Modell startet
- **THEN** kann er Rechercheaufträge anhand des KG, offener Kandidaten und zulässiger Incentive-Prioritäten auswählen und vollständig durchführen

#### Scenario: Reward priorisiert eine Evidenzlücke
- **WHEN** eine offene Aufgabe einen erwarteten Wissensnutzen und eine ausstehende, noch nicht abgerechnete Beitragsaufgabe besitzt
- **THEN** darf sie früher recherchiert werden, während Quellen-, Konflikt-, Ontologie- und Promotionsgates unverändert gelten

### Requirement: Graphgestützte CLI-Ausführung

Der CLI-Einstieg von `orchestrator.knowledge_growth` SHALL denselben graphgestützten Extraktions-, Grounding- und Verifikationspfad wie der Growth-Service nutzen. Er SHALL begrenzten KG-Kontext bereitstellen, den `Grounder` zur Disambiguierung bekannter Entitäten und Relationen einbinden und optionalen Dokumentabruf über ein explizites Flag oder die bestehende Umgebungsvariable (`LOGOS_ENABLE_DOCUMENT_FETCH=1`) unterstützen. Bei deaktiviertem Dokumentabruf oder fehlendem Volltext SHALL kein Suchsnippet als verifizierter Übernahmebeleg gewertet werden.

#### Scenario: CLI-Lauf nutzt Graphkontext und Grounder
- **WHEN** `orchestrator.knowledge_growth` über die CLI mit `--dry-run` gestartet wird
- **THEN** erhält der Extraktor begrenzten KG-Kontext aus dem veröffentlichten Wissensstand sowie den `Grounder`, ohne den aktiven KG zu verändern

#### Scenario: CLI-Lauf mit aktiviertem Dokumentabruf
- **WHEN** `orchestrator.knowledge_growth` mit aktiviertem Open-Access-Dokumentabruf gestartet wird
- **THEN** werden abgerufene Dokumente über die bestehenden Sicherheitsgrenzen geladen, ihre Passagen hashesicher zugeordnet und erst danach gegen die Promotionspolitik bewertet

### Requirement: Verbindliche Grenzen pro Lauf

Jeder Lauf SHALL Domänenmodus sowie Grenzen für Suchanfragen, inspizierte Publikationen, LLM-Aufrufe, Dokument-/Kontextumfang und Promotions einhalten. Die bisherigen Standardbudgets von zehn Suchanfragen, zwanzig Publikationen und fünf Promotions SHALL erhalten bleiben. Wiederholungsversuche SHALL gegen die jeweiligen Budgets zählen. Ein Lauf SHALL beendet werden, wenn keine zulässige Arbeit oder kein Budget mehr vorhanden ist; Wiederholung erfolgt ausdrücklich oder durch einen externen Scheduler.

#### Scenario: Fehler verbraucht Anfragebudget
- **WHEN** eine externe Anfrage fehlschlägt und wiederholt werden soll
- **THEN** zählt der Versuch gegen das Anfragebudget und es entsteht keine unbeschränkte Wiederholungsschleife

#### Scenario: Offener Recherchemodus
- **WHEN** ein Lauf Recherche außerhalb der Domänen-Allowlist erlaubt
- **THEN** bleiben Beleg-, Ontologie-, Konflikt- und Promotionsprüfungen unverändert verbindlich

### Requirement: Mutationsfreie Vorschau

Ein Dry-run SHALL geplante Entscheidungen einschließlich ihrer Gründe liefern, ohne Kandidaten, Recherchefortschritt, Quellen, Fakten, Indizes oder Modelle zu persistieren. Er SHALL bestehende Kandidaten und deren Belege lesend berücksichtigen, damit die Vorschau auf demselben Ausgangsstand wie eine tatsächliche Übernahme beruht. Externe Aufrufe SHALL weiterhin ausdrücklich angefordert und budgetiert sein.

#### Scenario: Bereits gespeicherte Evidenz vervollständigt einen Kandidaten
- **WHEN** ein Dry-run einen neuen Beleg zu einem bereits gespeicherten Kandidaten findet
- **THEN** bewertet er die kombinierte Evidenz im Speicher und meldet dieselbe geplante Entscheidung wie ein echter Lauf auf demselben Ausgangsstand, ohne Dateien zu ändern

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

### Requirement: Ein koordinierter Schreiber und aktualisierte Leser

Das System SHALL überlappende lokale Übernahmeläufe verhindern oder nacheinander ausführen. Nach erfolgreicher Veröffentlichung SHALL Grounding, symbolische Abfragen, Graphabfragen, Vektorsuche und optionale LNN-Signale denselben veröffentlichten KG-Stand referenzieren. Ein älteres neuronales Modell SHALL nicht als aktuell ausgegeben werden.

#### Scenario: Zwei lokale Wachstumsläufe
- **WHEN** ein zweiter Lauf während einer aktiven Veröffentlichung schreiben möchte
- **THEN** wartet er oder endet mit einem eindeutigen Belegt-Status, ohne die Dateien des ersten Laufs zu überschreiben

#### Scenario: Erste Abfrage nach erfolgreicher Übernahme
- **WHEN** ein neuer Fakt veröffentlicht wurde
- **THEN** sehen die folgenden Grounding- und Abfrageaufrufe den passenden neuen Stand statt veralteter Caches

### Requirement: Auditierbarer Laufbericht und Wiederaufnahme

Jeder Lauf SHALL Ausgangs- und Ergebnisversion, Recherchegründe, Budgetverbrauch, Quellenidentitäten, Kandidatenentscheidungen, tatsächliche Promotions und Fehler berichten. Bereits übernommene Kandidaten SHALL bei Wiederaufnahme nicht erneut als Wissenszuwachs zählen. Fehlgeschlagene externe Abrufe SHALL keine positiven Ersatzbelege erzeugen; sensible Zugangsdaten SHALL nicht im Bericht stehen.

#### Scenario: Unterbrechung nach erfolgreicher Veröffentlichung
- **WHEN** ein Lauf nach dem Commit, aber vor seinem Abschlussbericht unterbrochen wurde
- **THEN** erkennt der nächste Lauf den bereits veröffentlichten Batch und erzeugt keine zweite Promotion desselben Wissens

### Requirement: Reproduzierbare Abnahme des Rückkopplungskreislaufs

Das System SHALL einen offline reproduzierbaren Piloten mit eingefrorenem Wikidata-Teilgraphen und geprüften Publikationsauszügen besitzen. Die Abnahme SHALL einen echten neuen Entitäts-/Beziehungsfall, dessen Nutzung im zweiten Lauf, einen Gegenbeleg, eine zeitliche Revision und mindestens einen absichtlich ungültigen Beleg enthalten. Der Bericht SHALL korrekte Übernahmen, falsche Übernahmen, zurückgestellte Fälle, Dubletten und verwendete Belege getrennt ausweisen; Grounding-Genauigkeit allein SHALL nicht als Nachweis gelungenen Wissenswachstums gelten.

#### Scenario: Vollständiger Pilot über zwei Läufe
- **WHEN** der eingefrorene Pilot zweimal ausgeführt und anschließend wiederholt wird
- **THEN** wird der vorgesehene belegte Zuwachs veröffentlicht und im zweiten Lauf verwendet, ungültige oder widersprüchliche Kandidaten bleiben außerhalb der automatischen Übernahme, historische Antworten bleiben nachvollziehbar und eine Wiederholung erzeugt keine Dubletten

### Requirement: Positiver Open-Access-Live-Gate-Nachweis

Der opt-in Live-Dry-run SHALL nur nach ausdrücklicher Aktivierung externe Recherche, Dokumentabruf und LLM-Extraktion ausführen. Er SHALL bevorzugt nachweisbar zugängliche Open-Access-/PMC-Dokumente verarbeiten und Provider-Allowlist, Modellkonfiguration, Budgetverbrauch, KG-Kontext, erfolgreiche Dokumente, übersprungene Quellen und Extraktionsfehler in einem strukturierten Bericht ausweisen. Der Dry-run SHALL unabhängig vom Fehlerstatus weder Kandidaten, Quellen, Fakten, Indizes noch Modelle persistieren oder Promotions ausführen. Der Gate-Status SHALL bei relevanten Fehlern `blocked` statt `complete` sein; `complete` SHALL einen reproduzierbaren exakten Beleg aus einer zugänglichen Dokumentversion voraussetzen.

#### Scenario: Standardlauf bleibt ohne Netzwerk
- **WHEN** der Live-Dry-run ohne expliziten Aktivierungsschalter gestartet wird
- **THEN** beendet er sich ohne Netzwerkzugriff, ohne Mutation und mit einem `not_run`-Status

#### Scenario: Live-Lauf mit einzelnen Quellenfehlern
- **WHEN** ein aktivierter Lauf einige Dokumente laden kann und andere Quellen HTTP- oder Zugriffsfehler liefern
- **THEN** verarbeitet er die erfolgreichen Dokumente weiter, berichtet jede fehlgeschlagene Quelle und bleibt bei Fehlern `blocked`, ohne zu promoten

#### Scenario: Open-Access-Pilot besteht
- **WHEN** eine freigegebene Open-Access-Fixture abgerufen, korrekt identifiziert, mit KG-Kontext extrahiert und exakt belegt wurde
- **THEN** erhält der Live-Dry-run den Status `complete`, weist Dokument- und Kontextzähler aus und meldet weiterhin null Promotions

#### Scenario: Live-Lauf mit zugänglichem Dokument und gültiger Extraktion
- **WHEN** mindestens ein Dokument zugänglich ist, der KG-Kontext geladen wurde und die LLM-Antwort sowie Belegpassage strikt validiert werden
- **THEN** weist der Bericht den Lauf als erfolgreich durchgeführten mutationsfreien Gate-Lauf aus, ohne eine automatische Übernahme zu aktivieren

#### Scenario: Publisher-Zugriff bleibt eingeschränkt
- **WHEN** einige Quellen 403, 418 oder fehlenden Text liefern, aber mindestens eine Open-Access-Quelle erfolgreich verarbeitet wird
- **THEN** bleiben die Fehler einzeln sichtbar, der Lauf bleibt `blocked` und es wird nichts übernommen

#### Scenario: Wiederholbarer Modell- und Providerwechsel
- **WHEN** Modell oder zusätzliche öffentliche Provider über konfigurierte Laufzeitwerte geändert werden
- **THEN** verwendet der Lauf diese Werte nachvollziehbar, ohne die HTTPS-, Größen-, Redirect-, Evidenz- oder Nicht-Mutations-Gates zu lockern

#### Scenario: Wiederholung des positiven Piloten
- **WHEN** derselbe Open-Access-Pilot mit identischen Fixtures und Konfiguration wiederholt wird
- **THEN** bleiben Dokument-IDs, Passagen-Hashes, KG-Kontext und Gate-Entscheidung reproduzierbar und erzeugen keine Kandidaten- oder Promotionsdubletten

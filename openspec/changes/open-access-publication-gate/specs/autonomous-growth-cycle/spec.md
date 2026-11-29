## MODIFIED Requirements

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

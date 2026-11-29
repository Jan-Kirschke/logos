## ADDED Requirements

### Requirement: Opt-in Live-Dry-run-Gate

Der Live-Dry-run SHALL nur nach ausdrücklicher Aktivierung externe Recherche, Dokumentabruf und LLM-Extraktion ausführen. Er SHALL Provider-Allowlist, Modellkonfiguration, Budgetverbrauch, KG-Kontext, erfolgreiche Dokumente, übersprungene Quellen und Extraktionsfehler in einem strukturierten Bericht ausweisen. Der Dry-run SHALL unabhängig vom Fehlerstatus weder Kandidaten, Quellen, Fakten, Indizes noch Modelle persistieren oder Promotions ausführen. Der Gate-Status SHALL bei relevanten Fehlern `blocked` statt `complete` sein.

#### Scenario: Standardlauf bleibt ohne Netzwerk
- **WHEN** der Live-Dry-run ohne expliziten Aktivierungsschalter gestartet wird
- **THEN** beendet er sich ohne Netzwerkzugriff, ohne Mutation und mit einem `not_run`-Status

#### Scenario: Live-Lauf mit einzelnen Quellenfehlern
- **WHEN** ein aktivierter Lauf einige Dokumente laden kann und andere Quellen HTTP- oder Zugriffsfehler liefern
- **THEN** verarbeitet er die erfolgreichen Dokumente weiter, berichtet jede fehlgeschlagene Quelle und bleibt bei Fehlern `blocked`, ohne zu promoten

#### Scenario: Live-Lauf mit zugänglichem Dokument und gültiger Extraktion
- **WHEN** mindestens ein Dokument zugänglich ist, der KG-Kontext geladen wurde und die LLM-Antwort sowie Belegpassage strikt validiert werden
- **THEN** weist der Bericht den Lauf als erfolgreich durchgeführten mutationsfreien Gate-Lauf aus, ohne eine automatische Übernahme zu aktivieren

#### Scenario: Wiederholbarer Modell- und Providerwechsel
- **WHEN** Modell oder zusätzliche öffentliche Provider über konfigurierte Laufzeitwerte geändert werden
- **THEN** verwendet der Lauf diese Werte nachvollziehbar, ohne die HTTPS-, Größen-, Redirect-, Evidenz- oder Nicht-Mutations-Gates zu lockern

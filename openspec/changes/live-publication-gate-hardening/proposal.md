## Why

Der opt-in Live-Dry-run erreicht inzwischen Scholar-Ergebnisse, Dokumente und KG-Kontext, bleibt aber bei realen Publisher-Antworten oder nicht zugänglichen OpenAI-Modellen schwer diagnostizierbar. Der Gate muss zwischen erwartbaren Quellenfehlern, konfigurierbaren Provider-Grenzen und echten Extraktions-/Belegfehlern unterscheiden, ohne jemals auf unprüfbare Snippets oder Teilübernahmen zurückzufallen.

## What Changes

- Macht die Provider-Allowlist, das LLM-Modell und Abruflimits für den Live-Dry-run explizit konfigurierbar.
- Behandelt HTTP-, Encoding-, Redirect-, Modell- und Belegfehler pro Dokument als nachvollziehbare Laufbericht-Fehler statt als Prozessabbruch.
- Bewahrt die harte Evidenzregel: Nur exakt im gespeicherten Dokument gefundene Passagen dürfen Kandidatenbelege werden; abweichende LLM-Zitate bleiben blockiert.
- Ergänzt reproduzierbare Live-Gate-Fixtures und Tests für Provider-403/418, nicht verfügbares Modell, strukturierte Modellantworten, HTML/XML-Normalisierung und mutationsfreien Abbruch.
- Erweitert den Live-Bericht um erfolgreiche, übersprungene und fehlgeschlagene Dokumente sowie einen eindeutigen Gate-Status.

## Capabilities

### New Capabilities

Keine.

### Modified Capabilities

- `graph-grounded-extraction`: Der sichere, begrenzte Dokumentabruf, die strukturierte Extraktion und die exakte Belegzuordnung werden für reale Providerfehler und konfigurierbare Modelle präzisiert.
- `autonomous-growth-cycle`: Der opt-in Live-Dry-run erhält einen reproduzierbaren Gate-Vertrag, aggregierte Fehlerberichte und eine explizite Nicht-Promotion-Garantie.

## Impact

Betroffen sind `orchestrator/publications.py`, `orchestrator/knowledge_growth.py`, `orchestrator/live_dry_run.py`, Konfigurations-/CLI-Hilfe, Live-/Offline-Fixtures und Tests. Die Änderungen bleiben mutationsfrei im Dry-run; automatische Promotion wird weder durch Providerfehler noch durch LLM-Ersatzantworten aktiviert.

## Why

Der Live-Gate erreicht reale Scholar-Ergebnisse, scheitert aber häufig an Paywalls, Publisher-Schutzmechanismen und nicht zuverlässig zugänglichen Dokumentversionen. Dadurch bleibt der Dry-run zwar sicher, aber ein reproduzierbarer positiver Nachweis für Dokumentabruf, exakte Belegzuordnung und KG-Kontext fehlt.

## What Changes

- Bevorzugt nachweisbar zugängliche Open-Access-/PMC-Dokumente gegenüber beliebigen Publisher-Links.
- Ergänzt provider-spezifische Abrufstrategien, klare Zugriffsgründe und kontrollierte Wiederholungen ohne Allowlist- oder SSRF-Aufweichung.
- Verbindet Dokumentidentität, sichtbaren Text, exakte Passage und KG-Kontext in einem reproduzierbaren Live-Gate-Fall.
- Ergänzt positive, negative, unzugängliche und absichtlich ungültige Live-/Replay-Fixtures.
- Liefert einen vollständigen Gate-Bericht, der den Status nur bei erfolgreicher Belegzuordnung auf `complete` setzt.
- Hält den Release bis zum bestandenen Live-Gate als Pre-release zurück.

## Capabilities

### New Capabilities

Keine.

### Modified Capabilities

- `graph-grounded-extraction`: Zugängliche Dokumentquellen, provider-spezifische Abrufe und reproduzierbare Belegzuordnung werden erweitert.
- `autonomous-growth-cycle`: Der Live-Gate erhält einen positiven Open-Access-Pilotnachweis und klare Release-Abnahmekriterien.

## Impact

Betroffen sind `orchestrator/publications.py`, `orchestrator/live_dry_run.py`, `orchestrator/knowledge_growth.py`, Fixture-/Benchmarkdaten, Tests, README/DOCS und Release-Dokumentation. Es werden keine neuen Fakten automatisch übernommen; der gesamte Nachweis bleibt mutationsfrei.

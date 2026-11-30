## Why

Logos kann Wissen bereits evidenzbasiert sammeln und veröffentlichen, aber Beiträge, Rechercheaufwand und langfristige Qualität werden noch nicht systematisch bewertet. Ein auditierbares Incentive-System soll gute Wissensarbeit priorisieren und belohnen, ohne hohe LLM-Konfidenz, Claim-Menge oder kurzfristige Promotion mit Wahrheit zu verwechseln.

## What Changes

- Führt einen versionierten Reward-/Contribution-Ledger für Rechercheaufträge, Kandidaten, Evidenz und veröffentlichte Wissenszuwächse ein.
- Bewertet Neuheit, Quellenqualität, Unabhängigkeit, Konfliktauflösung, Wiederverwendung und langfristige Stabilität getrennt von der Wahrheits-/Promotionsentscheidung.
- Lässt Incentives die Recherchepriorität und Aufgabenvergabe beeinflussen, aber niemals `truth_status`, Policy-Gates oder Review-Entscheidungen überschreiben.
- Verhindert Belohnungen für Dubletten, erfundene Quellen, Selbstbestätigung, ungeprüfte Kandidaten oder später zurückgenommene Aussagen.
- Ergänzt transparente Reports, Budgetgrenzen, Replay und eine mutationsfreie Simulation von Reward-Abrechnungen.

## Capabilities

### New Capabilities

- `knowledge-incentive-ledger`: Auditierbare Beiträge, Qualitätsmetriken, Reward-Events, Settlement und Anti-Gaming-Regeln für evidenzbasierte Wissensarbeit.

### Modified Capabilities

- `autonomous-growth-cycle`: Recherchepriorisierung darf erwarteten Wissensnutzen und offene Incentive-Aufgaben berücksichtigen, ohne die fachlichen Evidenz- und Promotionsgates zu verändern.

## Impact

Betroffen sind `CandidateRepository`, `GrowthService`, die Recherchefront/Curiosity-Auswahl, Laufberichte, Publisher-/Versionsnachweise, CLI-Konfiguration und neue Offline-Tests. Das Datenmodell erhält einen separaten Ledger neben dem aktiven KG; bestehende Truth-Status-, Review- und Promotionsverträge bleiben kompatibel. Es wird zunächst kein Echtgeld-, Token- oder externer Zahlungsdienst eingeführt.

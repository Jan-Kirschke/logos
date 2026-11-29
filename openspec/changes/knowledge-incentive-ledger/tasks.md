## 1. Ledger-Modell und Speicherung

- [ ] 1.1 Definiere ContributionEvent, RewardFactor, RewardSettlement und Statusübergänge mit stabilen IDs; verifiziere Pflichtreferenzen, Policy-Version, Zeitstempel und ungültige Zustandswechsel.
- [ ] 1.2 Implementiere idempotente lokale Ledger-Ablage mit atomarem Schreiben, Replay und Dry-run-Vorschau; verifiziere Wiederholung ohne doppelte Events und unveränderten KG.
- [ ] 1.3 Verknüpfe Events mit Candidate-, Evidence-, Batch-, Assertion- und veröffentlichter Versions-ID; verifiziere fehlende oder fremde Referenzen als Fehler.

## 2. Qualitätsbewertung und Anti-Gaming

- [ ] 2.1 Implementiere getrennte begrenzte Faktoren für Neuheit, Quellenqualität, Unabhängigkeit, Konfliktauflösung, Wiederverwendung und Stabilität; verifiziere eine erklärbare Score-Zusammensetzung ohne Truth-Status-Nebenwirkung.
- [ ] 2.2 Erkenne doppelte Werke, gemeinsame Ursprünge, synthetische Quellen, Selbstreferenzen und wiederholte Einreichungen; verifiziere null settled Reward für manipulierte oder ungeprüfte Beiträge.
- [ ] 2.3 Implementiere Hold-/Reversal-Prüfung nach Quellenrückzug, Revision oder Konflikt; verifiziere, dass bereits veröffentlichte historische Aussagen nicht mutiert werden.

## 3. Growth-Integration

- [ ] 3.1 Ergänze offene Reward-Aufgaben und erwarteten Wissensnutzen als optionalen Tie-Breaker in der Research-Front; verifiziere, dass fachliche Policy-Gates unverändert bleiben.
- [ ] 3.2 Ergänze Reward-Faktoren, Settlement-Status und Modell-/KG-Version im GrowthReport und in der mutationsfreien CLI-Vorschau; verifiziere JSON-Ausgabe ohne Geheimnisse.
- [ ] 3.3 Führe einen Offline-Zweilauf mit neuem Wissensbeitrag, Folgezyklus, Konflikt und wiederholter Einreichung aus; verifiziere Priorisierung, genau einmal gezählte Settlements und keine falschen Promotions.

## 4. Pilot, Datenschutz und Dokumentation

- [ ] 4.1 Ergänze einen kleinen internen Incentive-Pilot mit anonymisierten Beitragenden, erklärbaren Rewards und absichtlich manipulierten Kontrollfällen; verifiziere die getrennte Darstellung von Forschungsmetrik und Wahrheit.
- [ ] 4.2 Aktualisiere README, DOCS und CLI-Hilfe zu Incentive-Grenzen, Anti-Gaming, Datenschutz, Dry-run und fehlender Echtgeld-/Token-Unterstützung; verifiziere dokumentierte Offline-Kommandos.
- [ ] 4.3 Führe die vollständige Offline-Testsuite, beide Grounding-Benchmarks und den Incentive-Pilot aus; verifiziere unveränderte Grounding-Ziele und ein mutationsfreies zweites Replay.

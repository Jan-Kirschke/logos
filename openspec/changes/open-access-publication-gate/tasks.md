## 1. Open-Access-Quellen

- [ ] 1.1 Ergänze eine Open-Access-/PMC-first-Auswahl und provider-spezifische Dokumenteingänge; verifiziere bevorzugte Auswahl, zulässige Hosts und weiterhin blockierte Paywall-/Bot-Schutzantworten mit Fake-Sessions.
- [ ] 1.2 Ergänze deterministische PMC/JATS-/HTML-zu-Sichttext-Normalisierung mit Dokument-ID, Werkbezug, Textart, Abrufzeit und Hash; verifiziere stabile Wiederholung und falsche Dokumentzuordnung.
- [ ] 1.3 Ergänze begrenzte Retry-/Fehlerklassifikation für temporäre Netzwerkfehler, 403/418, Paywall und nicht unterstützte Inhalte; verifiziere, dass keine Schutzmechanismen umgangen und keine Snippets promotet werden.

## 2. Evidence-Mapping und Gate-Bericht

- [ ] 2.1 Ergänze einen reproduzierbaren Beleg-Mapping-Bericht mit Dokument-ID, Hash, Passage, Position, Stance und Fehlergrund; verifiziere echte Passagen, Paraphrasen, Negation und Bedingungen.
- [ ] 2.2 Ergänze im Live-Gate einen positiven Abnahmestatus mit Mindestkriterien für zugängliches Dokument, KG-Kontext, exakte Passage, null Promotion und null Mutation; verifiziere `complete` und `blocked` getrennt.
- [ ] 2.3 Erweitere den Laufbericht um Provider, Zugriffsart, übersprungene Quellen, erfolgreiche Quellen und Modell-/KG-Version; verifiziere JSON- und CLI-Ausgabe offline.

## 3. Fixtures und Wiederholbarkeit

- [ ] 3.1 Ergänze zulässig verwendbare Open-Access-/PMC-Fixtures mit mindestens einem positiven, negativen, unzugänglichen und absichtlich ungültigen Kontrollfall; verifiziere Dokumentidentität und erwartete Entscheidung je Fall.
- [ ] 3.2 Führe den vollständigen Offline-Pilot in einer temporären Projektkopie zweimal aus; verifiziere identische Dokument-/Passagen-IDs, KG-Kontext und null Kandidaten-/Promotionsdubletten.
- [ ] 3.3 Ergänze einen ausdrücklich aktivierbaren Live-Test für den positiven Gate-Nachweis und dokumentiere bei fehlendem Zugang den ausstehenden Nachweis, ohne den Offline-Test zu entwerten.

## 4. Release-Abnahme

- [ ] 4.1 Aktualisiere README, DOCS und CLI-Hilfe zu Open-Access-first, Providergrenzen, Gate-Kriterien und dem Status `blocked` versus `complete`; verifiziere die dokumentierten Offline-Kommandos.
- [ ] 4.2 Führe die vollständige Offline-Testsuite, beide Grounding-Benchmarks und den Open-Access-Live-Gate aus; verifiziere unveränderte Grounding-Ziele und einen mutationsfreien Lauf.
- [ ] 4.3 Ändere `v0.1.0` erst nach bestandenem Offline- und Live-Gate von Pre-release auf Stable und dokumentiere den Nachweis im Release-Text.

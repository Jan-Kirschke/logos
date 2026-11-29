## 1. Context-Schema und Speicherung

- [x] 1.1 Definiere ContextWorkspace, ContextScope, PremiseEntry, ContextEvidence und ContextGap mit stabilen IDs, KG-Version und Abschlussstatus; verifiziere Pflichtfelder, Referenzen und Statusübergänge.
- [x] 1.2 Implementiere idempotente lokale Workspace-Ablage mit Snapshot-/Inhaltsfingerprint, atomarem Schreiben und mutationsfreier Vorschau; verifiziere Replay ohne KG-Mutation.
- [x] 1.3 Trenne globale Assertions, vorläufige Kandidaten, Ableitungen, Gegenbelege und unbekannte Prämissen im Workspace; verifiziere, dass vorläufige Einträge nicht als globale KG-Fakten geladen werden.

## 2. Kontextaufbau für Fragen

- [x] 2.1 Baue aus Parser-/Grounding-Ergebnis, KG-Nachbarschaft und Query-Parametern einen begrenzten Workspace; verifiziere Entitäten, Relationen, Bedingungen, Zeit und Ort mit stabiler Auswahl.
- [x] 2.2 Ergänze Mehrprämissen- und Lückenanalyse; verifiziere unbekannte, widersprüchliche und unzureichend grounded Prämissen ohne erfundene Negation.
- [x] 2.3 Ergänze historische und kontextgebundene Sichtberechnung über `known_at`, `valid_at` und Scope; verifiziere keine Vermischung nicht überlappender Zeit-/Ortsbereiche.

## 3. Pipeline-, Query- und Growth-Integration

- [x] 3.1 Erweitere Answer/Verdict/Trace und strukturierte Queries optional um `context_id`, Prämissenstatus, offene Lücken und Workspace-Status; verifiziere Rückwärtskompatibilität einfacher Queries.
- [x] 3.2 Übergib denselben Workspace an Grounder, Evidence-Extraktion, PromotionPolicy und RewardLedger; verifiziere, dass Rewards nur Priorisierung beeinflussen und Truth-/Promotion-Gates unverändert bleiben.
- [x] 3.3 Ergänze MCP-/CLI-Ausgaben für Kontextbericht, Quellen, Gegenbelege und offene Lücken; verifiziere JSON-Ausgabe ohne private Dokumentinhalte oder Zugangsdaten.

## 4. Pilot und Abnahme

- [x] 4.1 Ergänze Biologie-Fixtures für eine einfache Frage, eine Mehrprämissenfrage, einen Zeit-/Ortskonflikt und eine absichtlich fehlende Prämisse; verifiziere erwartete Workspace-Statuswerte.
- [x] 4.2 Führe den Offline-Pilot über zwei Läufe mit Workspace-Snapshots aus; verifiziere stabile Kontextfingerprints, Wiederverwendung neuer Evidenz und null globale Mutationen im Dry-run.
- [x] 4.3 Führe die vollständige Offline-Testsuite, beide Grounding-Benchmarks und den Kontext-Pilot aus; verifiziere unveränderte Grounding-Ziele und dokumentiere Grenzen der Kausalitäts-/Vollständigkeitsanalyse.

## 5. Dokumentation

- [x] 5.1 Aktualisiere README, DOCS und CLI-Hilfe zum Context Workspace, Prämissenstatus, Zeit-/Ort-Scope, offenen Lücken und der Trennung von globalem KG und temporärer Analyse; verifiziere die dokumentierten Offline-Kommandos.

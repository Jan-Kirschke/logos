## 1. Fragepipeline und Workspace-Erstellung

- [x] 1.1 Ergänze einen Pipeline-Einstieg, der unterstützte Frage, eindeutige Grounding-Ergebnisse und `StructuredQuery` in einem Ablauf teilt; verifiziere Parsing und Query-Felder mit Orchestrator-Tests.
- [x] 1.2 Erstelle und speichere bei erfolgreicher Query einen Workspace mit dem verwendeten KG-Stand und gib Antwort sowie Snapshot-Referenzen zurück; verifiziere Replay über `WorkspaceStore.load` und null globale KG-Mutationen.
- [x] 1.3 Stelle sicher, dass Parser-, Grounding- und Query-Fehler keinen Snapshot speichern; verifiziere je einen Fehlerfall samt unverändertem Workspace-Verzeichnis.

## 2. MCP-Werkzeug und Verträge

- [x] 2.1 Ergänze die testbare Toolfunktion und den FastMCP-Wrapper für `ask_with_context(question)`; verifiziere Schema und JSON-sichere Erfolgs-/Fehlerausgaben.
- [x] 2.2 Ergänze MCP-Tests für Erfolg, nicht unterstützte Frage, nicht eindeutiges Grounding und Berichtswiederabruf mit `context_id` plus Fingerprint; verifiziere Rückwärtskompatibilität bestehender Tools.

## 3. Pi-Skill und Dokumentation

- [x] 3.1 Erstelle `.pi/skills/context-workspace/SKILL.md` mit Aufrufablauf, unterstützten Grenzen, Klärungsfällen und Berichtswiederabruf; verifiziere, dass der Skill keine Skriptausführung oder unbelegte Aussagen anweist.
- [x] 3.2 Aktualisiere README und DOCS mit Tool-Beschreibung, Beispielen und Parsergrenzen; verifiziere dokumentierte Namen, Argumente und Report-Pfad.

## 4. Integration

- [x] 4.1 Führe die vollständige Offline-Testsuite aus und prüfe erfolgreiche Workspace-Erstellung samt null KG-Mutationen; dokumentiere das Testergebnis.

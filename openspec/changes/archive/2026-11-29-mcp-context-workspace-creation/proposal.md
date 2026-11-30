## Why

Context Workspaces können aktuell nur aus Python heraus erstellt und gespeichert werden; das MCP stellt lediglich den Bericht eines bereits gespeicherten Snapshots bereit. Dadurch kann ein Pi-Nutzer keine Frage direkt als nachvollziehbaren Workspace bearbeiten, ohne selbst Python-Code oder IDs zu liefern.

## What Changes

- Ergänzt ein MCP-Werkzeug, das eine natürlich formulierte, vom bestehenden Parser unterstützte Frage verarbeitet, einen Workspace erstellt und speichert und Ergebnis, Status sowie `context_id` und Fingerprint zurückgibt.
- Gibt bei nicht unterstützten oder nicht eindeutig geerdeten Fragen einen klaren Fehler bzw. eine Rückfrage aus und speichert keinen irreführenden Snapshot.
- Ergänzt einen Pi-Skill, der das MCP-Werkzeug für Nutzerfragen verwendet, dessen Grenzen erklärt und bei fehlender Grounding-Eindeutigkeit nachfragt.
- Dokumentiert und testet den Ablauf; bestehende MCP-Tools und der Report-Zugriff bleiben rückwärtskompatibel.

## Capabilities

### New Capabilities

### Modified Capabilities
- `contextual-evidence-workspaces`: Workspace-Erstellung und Speicherung werden über MCP zugänglich; die Pi-Integration erhält einen geführten natürlichsprachlichen Ablauf.

## Impact

Betroffen sind `m3/tools.py`, `m3/mcp_server.py`, die bestehende Parser-/Grounding-/Orchestrator-Pipeline, Workspace-Speicherung und MCP-Tests, README/DOCS sowie ein projektspezifischer Pi-Skill unter `.pi/skills/`. Keine neue Abhängigkeit. Der erste Umfang nutzt ausschließlich Frageformen, die der vorhandene Parser zuverlässig unterstützt; allgemeine Mehrprämissen- oder beliebige Freitextanalyse wird nicht versprochen.

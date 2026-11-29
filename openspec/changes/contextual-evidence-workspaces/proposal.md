## Why

Logos kann einzelne Aussagen evidenzbasiert beantworten, aber die Qualität einer Antwort hängt oft vom gesamten Kontext ab: mehrere Prämissen, Entitäten, Bedingungen, Zeit-/Ortsbezug, Quellen und Gegenbelege. Ein erstklassiger Context Workspace soll diesen Gesamtkontext nachvollziehbar bündeln, ohne vorläufige Kontextdaten automatisch als globales Wissen zu veröffentlichen.

## What Changes

- Führt einen kontextuellen Arbeitsbereich für jede komplexe Frage oder Recherche ein.
- Trennt globale KG-Aussagen, vorläufige Prämissen, Ableitungen, Gegenbelege und offene Evidenzlücken.
- Bewahrt Zeit, Ort, Bedingungen, Wissensversion und relevante Quellen im Gesamtkontext.
- Gibt Mehrprämissen-Antworten mit Kontextstatus, offenen Lücken und Konflikten aus.
- Verknüpft Context Workspaces optional mit GrowthService, Evidence und Incentive-Ledger.
- Verhindert automatische Globalpromotion aus einer bloßen Kontextanalyse.

## Capabilities

### New Capabilities

- `contextual-evidence-workspaces`: Reproduzierbare, begrenzte Arbeitskontexte für Mehrprämissenfragen, Evidenz und offene Unsicherheiten.

### Modified Capabilities

- `evidence-aware-reasoning`: Abfragevertrag und zeit-/kontextbezogene Auswertung berücksichtigen optionale Context Workspaces und Mehrprämissenlücken.

## Impact

Betroffen sind neue Context-/Premise-Schemas, Query-/Answer-/Trace-Verträge, KG-Kontextaufbau, Evidence-/Growth-/Incentive-Integration, MCP-/CLI-Ausgaben, Biologie-Fixtures und Offline-Tests. Einfache bestehende Queries bleiben rückwärtskompatibel; globale KG-Dateien werden durch einen Workspace-Dry-run nicht verändert.

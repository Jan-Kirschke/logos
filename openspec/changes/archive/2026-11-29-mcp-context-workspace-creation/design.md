## Context

Siehe `proposal.md` für Motivation und `specs/contextual-evidence-workspaces/spec.md` für den Verhaltensvertrag. Der MCP-Server hält die Agent-Tools in `m3/tools.py` und exponiert sie als dünne FastMCP-Wrapper. Die Fragepipeline parst, groundet und beantwortet eine begrenzte Menge natürlicher Ja/Nein-Fragen. Der Workspace-Builder erwartet bereits validierte `StructuredQuery`-Objekte; Speicherung und Fingerprinting stellt `WorkspaceStore` bereit.

## Goals / Non-Goals

**Goals:**
- Eine MCP-Aufrufgrenze für Frage, Antwort und Workspace-Snapshot bereitstellen.
- Die bestehende Parsing-, Grounding-, Antwort- und Workspace-Logik wiederverwenden.
- Bei Parsing-/Grounding-Fehlern keinen Snapshot schreiben.
- Einen Pi-Skill bereitstellen, der das Tool passend und ohne selbstgeschriebene Skripte nutzt.

**Non-Goals:**
- Keine beliebige Freitext-, Mehrprämissen- oder autonome Recherchepipeline.
- Keine Änderungen am veröffentlichten KG und keine neuen Fakten durch Workspace-Erstellung.
- Keine vom Skill ausgeführten Shell-Skripte und keine neue Abhängigkeit.

## Decisions

### 1. MCP bietet einen kombinierten Frage-und-Kontext-Ablauf

Ein Agent-facing Tool wie `ask_with_context(question)` übernimmt die Orchestrierung. Die Orchestrator-Pipeline erzeugt innerhalb desselben Ablaufs aus der unterstützten Frage und eindeutig geerdeten IDs die strukturierte Abfrage, baut den Workspace auf, speichert ihn über `WorkspaceStore` im Standardverzeichnis und berechnet die Antwort mit diesem Workspace. Die MCP-Antwort enthält Antwortstatus/-begründung, kompakten Kontextstatus, `context_id` und Fingerprint. Fehler im Parse-, Grounding- oder Query-Schritt werden als Fehler-/Klärungsresultat ausgegeben; ohne valide Analyse erfolgt kein Snapshot.

**Alternative:** Pi müsste mehrere Tools aufrufen, IDs zusammenführen und einen Python-Aufruf simulieren. Das dupliziert Orchestrierungslogik im Prompt und ist fehleranfällig. Ein Tool, das beliebigen Python-Code ausführt, wäre unnötig und nicht sicher.

### 2. Vorhandene Grammatik und Grounder begrenzen die automatische Erstellung

Die erste Version verwendet nur die existierende Fragepipeline und deren eindeutiges Grounding. Für nicht unterstützte Frageformen oder mehrdeutige Treffer wird nicht geraten. Die Antwort nennt die Grenze bzw. bittet um Präzisierung. Erweiterungen für Mehrprämissenfragen benötigen später einen expliziten Parser-/Query-Vertrag.

**Alternative:** Vom Modell frei erzeugte strukturierte Queries ungeprüft übernehmen. Das könnte falsche IDs oder Relationen als Analysegrundlage speichern.

### 3. Bestehende Workspace-Speicherung und Report-Tool bleiben maßgeblich

Das Tool speichert unveränderliche Snapshots über `WorkspaceStore(default_workspace_dir())` und gibt dessen Fingerprint aus. Der bestehende `context_workspace_report(context_id, fingerprint)` bleibt der Wiederabrufpfad; bestehende Tools und Rückgabeformen werden nicht ersetzt.

**Alternative:** Einen zweiten Speicher oder einen zweiten Report-Mechanismus einführen. Das würde Fingerprinting und Verhalten auseinanderlaufen lassen.

### 4. Pi-Skill ist eine dünne Nutzungsanleitung

Der Skill liegt im Projekt unter `.pi/skills/context-workspace/SKILL.md`. Er beschreibt, wann `ask_with_context` verwendet wird, welche Frageformen unterstützt sind, wie Erfolgs-/Fehlerresultate präsentiert und wie gespeicherte Berichte anhand der zurückgegebenen IDs abgerufen werden. Er enthält keine KG-Logik und darf fehlendes Grounding nicht durch eine Behauptung ersetzen.

**Alternative:** Die MCP-Funktion nur im Skill nachbilden. Das bindet das Verhalten an Pi und lässt anderen MCP-Clients dieselbe Funktion fehlen.

## Risks / Trade-offs

- **Parser unterstützt nur einen begrenzten Fragesatz** → Fehlerzustand sichtbar machen und keine Snapshots bei Parse-/Grounding-Fehlern schreiben; spätere Grammar-Erweiterung separat planen.
- **Workspace und Antwort könnten auf unterschiedlichen KG-Ständen basieren** → denselben geladenen KG-/Pipeline-Stand für Query und Snapshot verwenden und KG-Version im Workspace erhalten.
- **Speicherung schreibt lokale Daten** → nur den bereits vorgesehenen Workspace-Snapshot schreiben; der KG bleibt unverändert und Berichtsausgaben bleiben auf Metadaten/Referenzen begrenzt.

## Migration Plan

1. Die Orchestrierung so erweitern, dass strukturierte Frage, Antwort und Workspace-Erzeugung denselben Parse-/Grounding-Lauf teilen.
2. Die Python-Toolfunktion und den MCP-Wrapper mit Success-, Parse-, Grounding- und Speicherfehler-Tests ergänzen.
3. Den Pi-Skill sowie README/DOCS für Tool, Grenzen und Report-Wiederabruf ergänzen.
4. Offline-Test-Suite und MCP-Tests ausführen; bestehende Tool-Verträge und Null-KG-Mutation verifizieren.

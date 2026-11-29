## Context

Der aktuelle Abfragevertrag liefert Wahrheitsstatus und Provenienz für einzelne Aussagen. KG-Kontext wird bereits für Grounding und Extraktion bereitgestellt, ist aber noch kein eigenständiger, über mehrere Prämissen nachvollziehbarer Arbeitsbereich. Kandidaten, Evidenz, Revisionen und Rewards existieren getrennt; es fehlt die gemeinsame Kontextansicht für eine konkrete Frage.

## Goals / Non-Goals

**Goals:**

- Einen kleinen, reproduzierbaren Context Workspace als gemeinsame Sicht für Parser, Grounder, Query, Evidence und Reports einführen.
- Globales Wissen, vorläufige Kontextprämissen, Ableitungen, Gegenbelege und offene Lücken trennen.
- Zeit, Ort, Bedingungen und Wissensversion auf den Gesamtkontext anwenden.
- Bestehende einfache Queries kompatibel halten.
- Context Workspaces mutationsfrei archivieren und nur über Promotion global wirksam werden lassen.

**Non-Goals:**

- Kein allgemeiner Theorem-Prover oder vollständiger Kausalitätsautomat.
- Keine automatische Wahrheit aus Kontextkonsistenz.
- Keine neue Datenbank; zunächst lokale YAML/JSON-Ledger und bestehende Indizes.
- Keine neue UI als Voraussetzung; CLI/MCP/Reports reichen für den ersten Schritt.

## Decisions

### 1. Context Workspace als tiefer Arbeitsbereich

Ein kleiner öffentlicher Interface-Vertrag enthält `context_id`, Ausgangsfrage, KG-Version, Scope, Prämissen, Quellen, Gegenbelege, offene Lücken und Abschlussstatus. Die interne Zusammenführung, Deduplizierung und Statusberechnung bleibt im Workspace-Modul. So verwenden Query, Growth und Incentive-Ledger dieselbe Kontextsicht.

**Alternative:** Jede Pipeline-Stufe führt eigene Kontextlisten. Das würde Parser, Grounder, Evidence und Reports erneut auseinanderlaufen lassen.

### 2. Globaler KG und temporärer Kontext getrennt speichern

Der Workspace referenziert globale IDs und Versionen, kopiert aber nur die für die Frage benötigte Evidenz-/Prämissenansicht. Vorläufige Kandidaten und Ableitungen erhalten eigene Statuswerte und dürfen nicht als globale Assertions geladen werden.

**Alternative:** Vorläufige Aussagen direkt in den aktiven KG schreiben und später markieren. Das verletzt die bestehende Nicht-Mutations- und Provenienzgarantie.

### 3. Statusberechnung ohne Truth-Shortcuts

Der Workspace berechnet `complete`, `incomplete`, `conflicted` oder `blocked` aus Prämissen- und Evidenzstatus. `unknown` bleibt unbekannt; fehlende Kanten, LNN-Scores und Reward-Scores sind keine Negation. Der bestehende `truth_status` einer direkten Aussage bleibt maßgeblich für diese Aussage.

**Alternative:** Einen Gesamtvertrauenswert als Antwort ersetzen. Das würde Unsicherheit und Konflikte verdecken.

### 4. Context als Priorisierungs- und Reward-Seam

Research-Tasks und Incentive-Events können auf offene Lücken und erwarteten Informationsnutzen des Workspace verweisen. Diese Signale priorisieren Arbeit, verändern aber weder PromotionPolicy noch Wahrheit. Eine abgeschlossene Analyse erzeugt erst nach explizitem Review einen Publisher-Batch.

## Risks / Trade-offs

- **Kontextobjekte können sehr groß werden** → harte Knoten-, Text-, Quellen- und Prämissenbudgets sowie stabile Hashes.
- **Mehrere Statusmodelle können verwirren** → direkte Truth-States und Workspace-Abschlussstatus klar getrennt dokumentieren.
- **Vorläufige Ableitungen könnten versehentlich global gelesen werden** → eigene IDs/Status und Loader-/Publisher-Gates.
- **Zeit-/Ortvergleich bleibt fachlich unvollständig** → unbekannte Kompatibilität sichtbar halten, nicht raten.

## Migration Plan

1. Workspace-Schema und loader-/report-freundliche lokale Speicherung hinzufügen, ohne bestehende Queries zu ändern.
2. Einfache Query als Workspace mit einer Prämisse und anschließend Mehrprämissen-Fixtures abbilden.
3. Growth-/Evidence-/Incentive-Aufgaben optional mit `context_id` verknüpfen.
4. MCP/CLI-Reports um Kontextstatus und offene Lücken erweitern.
5. Offline-Pilot und Benchmarks erneut ausführen; keine Migration bestehender globaler Assertions erforderlich.

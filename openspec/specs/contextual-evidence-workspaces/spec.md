# contextual-evidence-workspaces Specification

## Purpose

Diese Fähigkeit macht den relevanten Gesamtkontext einer Frage zu einem erstklassigen, nachvollziehbaren Arbeitsbereich. Sie verbindet mehrere Prämissen, Entitäten, Bedingungen, Zeitbezüge, Quellen, Gegenbelege und offene Unsicherheiten, ohne vorläufige Kontextdaten automatisch als globales Wissen zu veröffentlichen.

## Requirements

### Requirement: Kontext als erstklassiger Arbeitsbereich

Jede komplexe Frage oder Recherche SHALL einen identifizierbaren Context Workspace mit Ausgangsfrage, relevanten Entitäten, Prämissen, Bedingungen, Zeit-/Ortsbezug, Quellen und offenen Fragen bilden können. Der Workspace SHALL vom globalen veröffentlichten KG getrennt bleiben und einen reproduzierbaren Wissens-/Indexstand referenzieren.

#### Scenario: Frage erzeugt einen Arbeitskontext
- **WHEN** eine Frage mehrere Entitäten, Prämissen oder Einschränkungen enthält
- **THEN** erhält sie einen Context Workspace, der diese Elemente und ihre Beziehungen nachvollziehbar zusammenführt

#### Scenario: Einfache Frage bleibt kompatibel
- **WHEN** eine Frage nur eine direkt abfragbare Aussage enthält
- **THEN** kann sie weiterhin über den bestehenden Abfragevertrag beantwortet werden, ohne einen unnötig sichtbaren komplexen Workspace zu erzwingen

### Requirement: Prämissen und Kontextbeziehungen getrennt bewerten

Der Workspace SHALL direkte Beobachtungen, akzeptierte KG-Aussagen, vorläufige Kandidaten, abgeleitete Aussagen, Gegenbelege und unbekannte Prämissen getrennt kennzeichnen. Eine abgeleitete oder vorläufige Kontextbeziehung SHALL keine unabhängige Evidenz und keine globale Wahrheit erzeugen.

#### Scenario: Mehrere Prämissen stützen eine Analyse
- **WHEN** eine Frage auf mehreren zeitlich oder fachlich eingeschränkten Prämissen beruht
- **THEN** zeigt der Workspace jede Prämisse mit Status, Herkunft, Bedingungen und Abhängigkeiten statt nur ein zusammengefasstes Ja/Nein

#### Scenario: Fehlende Prämisse
- **WHEN** eine notwendige Prämisse nicht belegt oder nicht eindeutig gegrounded werden kann
- **THEN** bleibt die Analyse unvollständig oder unbekannt und benennt die fehlende Prämisse

### Requirement: Kontextuelle Zeit- und Gültigkeitssicht

Der Workspace SHALL einen angefragten Wissensstand, einen optionalen Gültigkeitszeitpunkt sowie relevante Zeit- und Ortsbedingungen speichern können. Aussagen mit nicht passendem oder unbekanntem Zeitbezug SHALL nicht stillschweigend in den Kontext übernommen werden.

#### Scenario: Kontext mit historischem Zeitraum
- **WHEN** eine Frage einen Zeitraum und eine Region einschränkt
- **THEN** enthält der Workspace nur passende oder ausdrücklich als unsicher markierte Aussagen und bewahrt den angefragten Kontext

### Requirement: Konflikt- und Lückenansicht

Der Workspace SHALL widersprechende Prämissen, unvereinbare Quellen, Identitätsunsicherheit und offene Evidenzlücken getrennt ausweisen. Ein Konflikt SHALL nicht durch eine aggregierte Belohnungs-, LLM- oder Ähnlichkeitszahl verborgen werden.

#### Scenario: Gegenbelege im Gesamtkontext
- **WHEN** zwei Quellen dieselbe kontextuelle Aussage gegensätzlich bewerten
- **THEN** zeigt die Analyse beide Seiten, ihre Herkunft und den ungelösten Konflikt

### Requirement: Kontextabschluss ohne automatische Globalpromotion

Ein Workspace SHALL als offen, beantwortet, blockiert oder archiviert abgeschlossen werden können. Das Abschließen eines Workspace SHALL den globalen KG nur über den bestehenden Review-, Promotion- und Publisher-Pfad verändern. Eine bloße Kontextanalyse SHALL keine neuen aktiven Fakten erzeugen.

#### Scenario: Analyse wird archiviert
- **WHEN** eine Analyse mit offenen Unsicherheiten abgeschlossen wird
- **THEN** bleibt ihr Kontextbericht reproduzierbar archiviert, ohne ungeprüfte Prämissen in den globalen KG zu schreiben

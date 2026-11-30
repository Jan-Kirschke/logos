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

### Requirement: Workspace-Erstellung über MCP

Ein MCP-Aufrufer SHALL eine natürlich formulierte Frage an Logos übergeben können. Für eine vom bestehenden Parser unterstützte und eindeutig geerdete Frage — sowohl für direkte KG-Properties als auch für defeasible Regeln — SHALL Logos eine Antwort berechnen, einen dazugehörigen Context Workspace erstellen und speichern sowie `context_id` und Snapshot-Fingerprint zurückgeben. Bei defeasible Regelabfragen SHALL der Workspace die Regelableitung beziehungsweise die blockierende Ausnahme als nachvollziehbare Prämisse bzw. offene Lücke erfassen, ohne globale Fakten zu mutieren oder Ableitungen als unabhängige Evidenz zu zählen. Optionale Zeit- und Orts-Scopes (`known_at`, `valid_at`, `location`) SHALL beim Workspace-Aufbau berücksichtigt werden und bei ungültiger oder unbekannter Orts-/Zeitangabe geschlossen ohne Snapshot-Schreibvorgang fehlschlagen. Das Ergebnis SHALL den Antwortstatus und eine kompakte Workspace-Zusammenfassung enthalten. Nicht unterstützte oder nicht eindeutig geerdete Fragen SHALL als solche erkennbar sein und SHALL keinen irreführenden Workspace-Snapshot speichern. Bestehende MCP-Abfragen und der Berichtszugriff SHALL kompatibel bleiben.

#### Scenario: Unterstützte Frage wird beantwortet und gespeichert
- **WHEN** ein MCP-Aufrufer eine unterstützte Frage mit eindeutig geerdeter Entität und Relation übergibt
- **THEN** erhält er Antwortstatus, Workspace-Zusammenfassung, `context_id` und Fingerprint, mit denen der gespeicherte Bericht abrufbar ist

#### Scenario: Defeasible Regelabfrage wird im Workspace nachvollziehbar beantwortet
- **WHEN** ein MCP-Aufrufer eine unterstützte Frage zu einer defeasible Regel (z. B. `Can white stork fly?` oder `Can chicken fly?`) über `ask_with_context` stellt
- **THEN** liefert die Antwort den korrekten Status (`confirmed` bei greifendem Default, `unknown` mit `holds=null` bei blockierender Ausnahme), speichert einen Workspace mit abgeleiteter Prämisse beziehungsweise Ausnahme-/Lückenbegründung und zählt keine bloße Regelableitung als unabhängige Evidenz

#### Scenario: Frage mit explizitem Zeit- oder Orts-Scope
- **WHEN** ein Aufrufer optionale `known_at`-, `valid_at`- oder `location`-Parameter an `ask_with_context` übergibt
- **THEN** filtert der Workspace Aussagen nach genau diesem Scope und weist nicht passende oder fehlende Orts-/Zeitbelege als fehlgeschlagenen Scope (`query_error` ohne Snapshot) beziehungsweise offene Lücke aus

#### Scenario: Frage kann nicht zuverlässig verarbeitet werden
- **WHEN** die Frage außerhalb der unterstützten Grammatik liegt oder Entität beziehungsweise Relation nicht eindeutig geerdet werden kann
- **THEN** erhält der Aufrufer einen klaren Fehler- oder Rückfragestatus und es wird kein Workspace-Snapshot als erfolgreiche Analyse gespeichert

#### Scenario: Workspace-Bericht abrufen
- **WHEN** der Aufrufer die zurückgegebene `context_id` und den Fingerprint an den bestehenden Berichtsabruf übergibt
- **THEN** erhält er den Bericht des gespeicherten Snapshots

### Requirement: Pi-Skill für Context-Workspace-Fragen

Der projektspezifische Pi-Skill SHALL Nutzer dabei unterstützen, eine Frage in natürlicher Sprache (inklusive mehrwortiger Entitätsnamen, unterstützter deutscher/englischer Muster, defeasible Regelabfragen sowie optionaler Zeit-/Orts-Parameter) über das MCP-Werkzeug zu stellen und das Antwort- und Workspace-Ergebnis verständlich zu präsentieren. Der Skill SHALL bei nicht unterstützten oder mehrdeutigen Eingaben die Einschränkung beziehungsweise nötige Klärung nennen und SHALL keine erfolgreiche Analyse vortäuschen.

#### Scenario: Nutzer stellt eine unterstützte Frage in Pi
- **WHEN** der Nutzer Pi eine unterstützte Frage zur KG (mit KG-Property oder defeasible Regel) stellt
- **THEN** verwendet Pi den MCP-Ablauf und zeigt Antwortstatus sowie Workspace-Referenzen an

#### Scenario: Pi kann die Frage nicht sicher weiterleiten
- **WHEN** die Frage nicht zuverlässig geparst oder geerdet werden kann
- **THEN** erklärt Pi die Grenze oder fragt gezielt nach, statt einen nicht belegten Workspace auszugeben

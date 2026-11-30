## ADDED Requirements

### Requirement: Workspace-Erstellung über MCP

Ein MCP-Aufrufer SHALL eine natürlich formulierte Frage an Logos übergeben können. Für eine vom bestehenden Parser unterstützte und eindeutig geerdete Frage SHALL Logos eine Antwort berechnen, einen dazugehörigen Context Workspace erstellen und speichern sowie `context_id` und Snapshot-Fingerprint zurückgeben. Das Ergebnis SHALL den Antwortstatus und eine kompakte Workspace-Zusammenfassung enthalten. Nicht unterstützte oder nicht eindeutig geerdete Fragen SHALL als solche erkennbar sein und SHALL keinen irreführenden Workspace-Snapshot speichern. Bestehende MCP-Abfragen und der Berichtszugriff SHALL kompatibel bleiben.

#### Scenario: Unterstützte Frage wird beantwortet und gespeichert
- **WHEN** ein MCP-Aufrufer eine unterstützte Frage mit eindeutig geerdeter Entität und Relation übergibt
- **THEN** erhält er Antwortstatus, Workspace-Zusammenfassung, `context_id` und Fingerprint, mit denen der gespeicherte Bericht abrufbar ist

#### Scenario: Frage kann nicht zuverlässig verarbeitet werden
- **WHEN** die Frage außerhalb der unterstützten Grammatik liegt oder Entität beziehungsweise Relation nicht eindeutig geerdet werden kann
- **THEN** erhält der Aufrufer einen klaren Fehler- oder Rückfragestatus und es wird kein Workspace-Snapshot als erfolgreiche Analyse gespeichert

#### Scenario: Workspace-Bericht abrufen
- **WHEN** der Aufrufer die zurückgegebene `context_id` und den Fingerprint an den bestehenden Berichtsabruf übergibt
- **THEN** erhält er den Bericht des gespeicherten Snapshots

### Requirement: Pi-Skill für Context-Workspace-Fragen

Der projektspezifische Pi-Skill SHALL Nutzer dabei unterstützen, eine Frage in natürlicher Sprache über das MCP-Werkzeug zu stellen und das Antwort- und Workspace-Ergebnis verständlich zu präsentieren. Der Skill SHALL bei nicht unterstützten oder mehrdeutigen Eingaben die Einschränkung beziehungsweise nötige Klärung nennen und SHALL keine erfolgreiche Analyse vortäuschen.

#### Scenario: Nutzer stellt eine unterstützte Frage in Pi
- **WHEN** der Nutzer Pi eine unterstützte Frage zur KG stellt
- **THEN** verwendet Pi den MCP-Ablauf und zeigt Antwortstatus sowie Workspace-Referenzen an

#### Scenario: Pi kann die Frage nicht sicher weiterleiten
- **WHEN** die Frage nicht zuverlässig geparst oder geerdet werden kann
- **THEN** erklärt Pi die Grenze oder fragt gezielt nach, statt einen nicht belegten Workspace auszugeben

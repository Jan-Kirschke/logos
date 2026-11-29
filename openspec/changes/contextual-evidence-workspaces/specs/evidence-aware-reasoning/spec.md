## MODIFIED Requirements

### Requirement: Konsistenter Abfragevertrag

Strukturierte Abfragen und Frageantworten SHALL einen expliziten Wahrheitsstatus sowie Begründung und Herkunft ausgeben. Das bestehende Feld `holds` SHALL bei bestätigt `true`, bei widerlegt `false` und bei unbekannt oder widersprüchlich `null` enthalten. Abfragen mit mehreren Prämissen SHALL zusätzlich den verwendeten Context Workspace, dessen Prämissenstatus und offene Lücken ausweisen können. Nicht geparste oder nicht identifizierte Fragen SHALL getrennt von einer erfolgreich identifizierten, aber unbekannten Aussage erkennbar sein. Listenabfragen SHALL nicht passende oder fehlende Treffer nicht als negative Fakten ausgeben.

#### Scenario: Unbekanntes Wissen im Dashboard oder MCP-Ergebnis
- **WHEN** eine erfolgreich identifizierte Aussage unbekannt ist
- **THEN** geben alle Abfrageoberflächen den unbekannten Status und `holds=null` aus, ohne ihn in Text oder Auswertung zu einem Nein umzuwandeln

#### Scenario: Nicht identifizierbare Entität
- **WHEN** die gemeinte Entität nicht eindeutig aufgelöst werden kann
- **THEN** nennt das Ergebnis den Grounding-Fehler und behauptet weder eine Widerlegung noch einen faktischen Konflikt

#### Scenario: Mehrprämissenfrage mit offener Lücke
- **WHEN** eine Antwort von mehreren Prämissen abhängt und mindestens eine davon unbekannt bleibt
- **THEN** weist der Antwortvertrag die offene Kontextlücke aus, statt sie als bestätigte Gesamtanalyse zu verbergen

### Requirement: Kontext- und zeitbezogene Auswertung

Strukturierte Abfragen SHALL Relation, optionales typisiertes Objekt, Bedingungen, gewünschten Wissensstand und optionalen Gültigkeitszeitpunkt berücksichtigen können. Mehrprämissenfragen SHALL einen getrennten Context Workspace mit relevanten Entitäten, Prämissen, Quellen, Gegenbelegen und offenen Lücken verwenden können. Der Standard SHALL den neuesten veröffentlichten Wissensstand verwenden. Zeitlich oder fachlich eingeschränkte Belege SHALL keine weitergehende Aussage ohne passende Einschränkungen bestätigen; unbekannte Gültigkeit SHALL bei einer ausdrücklich zeitbezogenen Frage nicht als passende Gültigkeit gelten.

#### Scenario: Historischer Wissensstand
- **WHEN** eine Aussage nachträglich korrigiert wurde und eine Abfrage einen Wissensstand vor der Korrektur anfordert
- **THEN** erhält der Aufrufer die damalige Bewertung und nicht rückwirkend die heutige

#### Scenario: Fehlender Zeitbeleg
- **WHEN** eine Frage ausdrücklich nach Gültigkeit im Jahr 2020 fragt und nur zeitlich unspezifizierte Belege vorliegen
- **THEN** wird keine Bestätigung für 2020 behauptet und die fehlende zeitliche Einordnung ist sichtbar

#### Scenario: Regionale und zeitliche Kontextgrenzen
- **WHEN** eine Mehrprämissenfrage Zeitraum und Region einschränkt
- **THEN** werden nicht passende Aussagen ausgeschlossen oder als unsicher markiert und nicht stillschweigend verallgemeinert

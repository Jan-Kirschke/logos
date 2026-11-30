## ADDED Requirements

### Requirement: Domänenübergreifende Startbestände und kanonische Überführung

Um ein breites, bias-armes Grounding aufzubauen, SHALL das System kuratierte, reproduzierbare Startbestände (über geprüfte Wikidata-Seed-Manifeste oder ausgewogene Domain-Bundles) über mehrere Domänen (`biology`, `materials`, `vehicles`) unterstützen, die neben typischen Default-Fällen ausdrücklich Ausnahmen, Kontrastfälle und mehrsprachige Labels/Aliase abdecken. Bestehende Legacy-Properties (`hasProperty`/`lacksProperty`) SHALL über den bestehenden Migrationspfad idempotent in kanonische `Assertion`s überführbar sein, sodass sowohl defeasible Abfragen als auch evidenzbasierte Abfragen und Context Workspaces denselben vollständigen Wissensstand nutzen. Die Herkunftskennzeichnung von Wikidata-Startwissen getrennt von wissenschaftlicher Publikationsevidenz SHALL dabei unverändert bleiben.

#### Scenario: Mehrsprachiges und ausgewogenes Grounding nach Seed-Übernahme
- **WHEN** ein kuratierter Startbestand mit Alltags- und Domänenentitäten inklusive deutscher und englischer Aliase freigegeben und gebaut wird
- **THEN** lösen Grounder und `ask_with_context` Anfragen auf diese Entitäten und ihre Aliase eindeutig auf, ohne dass Ausnahmen durch Default-Regeln verdeckt werden

#### Scenario: Kanonische Überführung von Legacy-Properties
- **WHEN** die Migration auf bestehende YAML-Entitäten mit Legacy-Properties angewendet und die Indizes neu gebaut werden
- **THEN** stehen die migrierten Fakten als kanonische `Assertion`s mit Quellenreferenz für `query_assertions` und `ask_with_context` bereit und ein zweiter Migrationslauf bleibt ein No-op

## Context

Siehe `proposal.md` für Motivation und `specs/graph-grounding/spec.md` für das Verhalten.

`Grounder.ground()` prüft derzeit zuerst ein einzelnes Lexikon-Mapping und sucht sonst Top-k-Treffer in LanceDB; `node_type_filter` ist der einzige strukturelle Filter. Der Grounder lädt bereits den `KnowledgeGraph` in den Speicher. Darin liegen `Entity.instanceOf`, `Concept.subClassOf` und die Antezedens-/Konsequenzfelder von Regeln. KuzuDB materialisiert dieselben vorhandenen Relationstypen, wird vom Grounder aber nicht verwendet. Parser und Orchestrator grounden mehrere Terme derselben Aussage nacheinander.

## Goals / Non-Goals

**Goals:**
- Bestehende Lexikon- und LanceDB-Treffer mithilfe eines optionalen Kontexts aus derselben Aussage disambiguieren.
- Bestehende KG-Typen und gerichtete Beziehungen als erklärbare Evidenz verwenden.
- Die bisherige Entscheidung ohne Kontext erhalten und bei ungelöster Kontext-Mehrdeutigkeit sicher ungegrounded bleiben.

**Non-Goals:**
- LNN ersetzen oder einen R-GCN/GNN trainieren.
- Neue Kausalrelationen, Ontologie-Layer oder externe Graphdatenbank einführen.
- Das Fehlen einer `HasProperty`-Kante als Negation interpretieren.

## Decisions

1. **Kandidaten weiter mit Lexikon und LanceDB erzeugen.** `node_type_filter` bleibt ein harter Filter. Lexikoneinträge werden so behandelt, dass gleichlautende Knoten nicht durch ein einzelnes Dictionary-Mapping verloren gehen. Ein eindeutiger exakter Treffer bleibt schnell; bei bereitgestelltem Kontext darf ein exakter, aber mehrdeutiger Treffer nicht vor der strukturellen Prüfung zurückgegeben werden.

2. **Graphkontext aus dem geladenen KnowledgeGraph auswerten.** Der Grounder besitzt ihn bereits. Kleine Traversierungen über `InstanceOf`, `SubClassOf` und die expliziten Regel-Felder reichen für die Baseline; eine zweite Kuzu-Verbindung oder ein allgemeiner Graph-Query-Framework wäre unnötig. `HasProperty`/`LacksProperty` für genau die abgefragte Aussage werden nicht als Grounding-Signal verwendet, damit die Grounding-Entscheidung nicht das zu prüfende Ergebnis vorwegnimmt.

3. **Graphkompatibilität lexikografisch vor Ähnlichkeit sortieren.** Bei kontextgestütztem Grounding kommen Kandidaten mit passender, expliziter typisierter Beziehung vor nicht gestützten Kandidaten; die LanceDB-Ähnlichkeit sortiert innerhalb derselben Kompatibilitätsstufe. Es wird kein additiver Gewichtungswert eingeführt. Eine Auswahl muss weiterhin die bestehende Mindest-Konfidenz erfüllen und eindeutig sein; andernfalls liefert der Grounder die Kandidaten ungegrounded zurück.

4. **Kontext optional und lokal zur Aussage halten.** Parser und Orchestrator reichen andere bereits erkannte Terme derselben Aussage als Grounding-Kontext weiter. Unabhängige Aufrufe ohne Kontext behalten das bisherige Verhalten. Eine optionale Evidenzliste im Grounding-Ergebnis/Trace enthält die Relationstypen und Knoten des verwendeten Pfads.

## Risks / Trade-offs

- **Der aktuelle KG ist dünn und hat keine expliziten Domain-/Range-Metadaten für Properties.** Graphkontext kann deshalb manche Mehrdeutigkeiten nicht lösen → ungegrounded zurückgeben; Domain-/Range-Schema nur ergänzen, falls konkrete Fälle es erfordern.
- **Zu breite Pfadsuche kann zufällige strukturelle Nähe als Kompatibilität werten.** Nur explizit festgelegte, typisierte Pfadmuster verwenden; keine beliebigen Mehr-Hop-Pfade.
- **Ein fehlender Pfad ist im offenen KG kein Gegenbeweis.** Fehlende Evidenz darf Kandidaten nicht als falsch markieren → ohne eindeutigen positiven Pfad keine kontextgestützte Auswahl.

## Migration Plan

Es ist keine Datenmigration erforderlich. Der optionale Kontext wird additiv an Grounder-Aufrufe übergeben; Aufrufer ohne Kontext bleiben kompatibel. Für einen Rollback werden die Kontextübergaben entfernt; Lexikon- und LanceDB-Grounding bleiben bestehen.

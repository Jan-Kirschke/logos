## Why

Der aktuelle Grounder wählt nach einem lexikalischen Treffer oder anhand der LanceDB-Ähnlichkeit, ohne die typisierten Beziehungen des Knowledge Graphs einzubeziehen. Bei mehrdeutigen Begriffen kann dadurch ein semantisch ähnlicher, aber strukturell unpassender Knoten an Clingo weitergegeben werden. Graphkontext soll das Grounding nachvollziehbar verbessern; Clingo bleibt für logische Wahrheit zuständig.

## What Changes

- Ergänzt das Grounding um optionalen, typisierten KG-Kontext zur Kandidatenprüfung und -rangfolge.
- Erhält Lexikon- und LanceDB-Suche als Kandidatengeneratoren sowie den bestehenden IR-Vertrag, wo möglich.
- Gibt bei fehlender oder nicht eindeutiger struktureller Evidenz weiterhin „ungegrounded“ mit Kandidaten zurück, statt einen Treffer zu erzwingen.
- Macht die verwendete Graph-Evidenz für aufrufende Pipeline und Trace nachvollziehbar.
- Führt in diesem Change **keinen GNN** und keine neuen kausalen Relationen ein; graphgestütztes Grounding ist die deterministische Baseline für eine spätere GNN-Evaluation.

## Capabilities

### New Capabilities
- `graph-grounding`: Groundet Begriffe unter Verwendung semantischer Kandidaten und kompatibler, typisierter KG-Struktur.

### Modified Capabilities

## Impact

Betroffen sind `m1/grounder.py`, der Grounding-IR in `m1/ir.py`, die Parser-/Orchestrator-Aufrufe und deren Tests. Wiederverwendet werden der geladene `KnowledgeGraph`, seine vorhandenen Relationstypen und LanceDB; neue Abhängigkeiten oder Änderungen an Clingo sind nicht vorgesehen.

# Recherche: Scale AI, neuro-symbolisches Lernen und kausales Logos

**Stand:** 16. September 2026  
**Frage:** Was lässt sich aus Scale AI und der Forschung für Logos übernehmen, insbesondere für verifizierbares logisches Lernen, Box-Embeddings, GNNs, Kausalität, Skalierung und neue Daten?

## Kurzfazit

Scale AI beschreibt öffentlich vor allem eine **daten- und evaluationszentrierte Produktionsmethode**: Daten sammeln, durch Fachexperten kuratieren, synthetische Daten erzeugen, Modelle testen/red-teamen und den Zyklus wiederholen. Die geprüften öffentlichen Scale-Seiten liefern keinen Beleg dafür, dass Scale im Kern dieselbe Clingo-/Box-/SCM-Architektur betreibt wie Logos. Die relevante Gemeinsamkeit ist der **Validation-/Evaluation-Loop**, nicht ein identisches Modell.

Für Logos ist folgende Kombination am sinnvollsten:

1. **Clingo** bleibt der exakte symbolische Prüfer.
2. **Box-Embeddings** modellieren Ontologie-Struktur und logische Nebenbedingungen geometrisch.
3. Ein **relationaler GNN** verarbeitet die heterogenen KG-Beziehungen und liefert Kandidaten/Plausibilität.
4. Ein **strukturelles Kausalmodell** behandelt Interventionen und Counterfactuals.
5. Trainingsdaten werden wie bei Scale/RG mit **Verifizierern, Expertenprüfung und feingranularen Evaluationen** aufgebaut.

Vektorgeometrie und neuronale Modelle sind dabei keine Wahrheitsbeweise. Sie liefern Approximation, Generalisierung und Kandidaten; formale Gültigkeit und kausale Aussagen brauchen explizite Modelle und Prüfungen.

## 1. Was Scale AI öffentlich beschreibt

### Data Engine

Scale beschreibt den Data Engine als wiederholten Zyklus aus „collect, curate and annotate data; train models and evaluate; repeat“. Genannt werden Expertenlabels, Datenqualität, Skalierung, synthetische Datengenerierung, RLHF, Red-Teaming und Modellevaluation [S1]. Die GenAI-Seite betont eine Kombination aus Automatisierung und menschlicher Expertise, insbesondere Linguisten, Programmierern und Fachexperten [S2].

**Übertragbar auf Logos:** Nicht ein großes Modell allein ist der Kern, sondern ein kontrollierter Datenprozess mit Qualitätskriterien, Fehleranalyse und erneuter Datenerzeugung.

### Scale-Labs-Forschung

- Die „Holistic Approach“-Arbeit kombiniert menschliche Expertise, KI-gestützte Bewertung und Red-Teaming, um Evaluation skalierbarer zu machen [S3].
- **Reasoning Gym** stellt prozedurale Generatoren und algorithmische Verifizierer für mehr als 100 Reasoning-Aufgaben bereit; Schwierigkeit und Datenmenge sind steuerbar [S4, S5].
- Die Untersuchung zu synthetischen Daten zeigt, dass keine Generierungsstrategie immer überlegen ist. Die richtige Strategie hängt unter anderem vom Verhältnis zwischen Teacher-Abfragen und Seed-Daten ab; Verifikation synthetischer Antworten ist ausdrücklich relevant [S6].
- Die Untersuchung zu Spurious Correlations zeigt, dass weder SFT noch DPO/KTO universell robust ist; das Ergebnis hängt von Aufgabe und Artefakt ab [S7].
- **SciPredict** findet bei experimentellen wissenschaftlichen Vorhersagen nur etwa 14–26 % Modellgenauigkeit und schlechte Vertrauenskalibrierung; hohe Selbstsicherheit ist dort kein verlässliches Qualitätsmerkmal [S8]. Das ist ein starkes Argument gegen eine ungeprüfte neuronale Kausalitäts- oder Wahrheitsschicht.
- **Coverage, Not Averages** argumentiert, dass Gesamtmetriken systematische Lücken verbergen können. Retrieval-Evaluation sollte semantische Abdeckung und Fehlerklassen sichtbar machen [S9].
- **ResearchRubrics** nutzt von Experten geschriebene, feingranulare Rubriken für faktische Fundierung und logische Qualität [S10].
- **ToolComp** bewertet nicht nur das Endergebnis, sondern auch Zwischenschritte; Prozess-Supervision generalisierte in den Experimenten besser als reine Outcome-Supervision [S11].

### Konsequenz für Logos

Die Scale-Lektion lautet nicht „mehr Daten ungeprüft in ein Modell kippen“, sondern:

```text
Daten → Experten/Regeln → Verifier → Training → Coverage/OOD-Evaluation → neue Daten
```

Das passt zu Logos' Provenance, Candidate-Staging und Clingo-Oracle. Neue Regeln und kausale Behauptungen sollten nicht allein durch ein LLM automatisch kanonisiert werden.

## 2. Forschung zu logischer Geometrie und Neuro-Symbolik

### Box-Embeddings

**BoxE** modelliert Entitäten als Punkte und Relationen als Hyperrechtecke. Die Arbeit adressiert Hierarchien, höherstellige Relationen und die Integration logischer Regeln im Knowledge-Base-Completion-Kontext [S14]. Das ist nicht exakt dasselbe wie „jedes Konzept ist eine Box“, aber die geometrische Idee ist für Logos relevant.

**BoxEL** modelliert Konzepte einer EL++-Ontologie als achsenparallele Boxen, Entitäten als Punkte und Beziehungen als affine Transformationen. Die Autoren geben eine Soundness-Aussage: Ein Embedding mit Loss 0 ist ein logisches Modell der Ontologie [S12]. Das bedeutet jedoch nur logische Konsistenz mit der eingegebenen Ontologie, nicht Wahrheit über die Welt und nicht Kausalität.

**Box²EL** modelliert sowohl Konzepte als auch Rollen als Boxen und behandelt komplexere Relationen; die Arbeit liefert ebenfalls theoretische Soundness-Resultate für die verwendete Beschreibungslogik [S13].

**Wichtige Einschränkung:** Die Vereinigungs- oder Bounding-Box zweier disjunkter Boxen ist keine exakte logische OR-Menge; sie enthält Zwischenbereiche. Boxen sind daher eine gut begründete Repräsentation für bestimmte Ontologie-Operationen, aber keine automatische vollständige Logik.

### Differenzierbare Logik

Logic Tensor Networks (LTN) bilden Prädikate, Konstanten, logische Operatoren und Quantoren in Tensoren bzw. reellwertige Wahrheitsgrade ab. Axiome werden als Lernziel bzw. Satisfaction-Loss verwendet [S15]. Das ist passend als lernbare Nebenbedingung, aber ein Wahrheitsgrad in `[0,1]` ist kein formaler Beweis.

Neural Logic Machines (NLM) repräsentieren Prädikate tensorbasiert und verwenden neuronale Operatoren für logische Regeln. Sie zeigen gute induktive Generalisierung auf kontrollierten relationalen Aufgaben [S16]. Die Ergebnisse sind relevant für synthetische Tests, belegen aber keine zuverlässige Generalisierung auf offene, rauschhafte Weltwissensdaten.

## 3. Forschung zu GNNs für Logos

**R-GCN** wurde ausdrücklich für stark multirelationale Knowledge Graphs entwickelt und nutzt Relationen beim Message Passing [S17]. Das passt besser zu Logos als eine normale GCN, weil `InstanceOf`, `SubClassOf`, `HasProperty`, `LacksProperty` und `AbnormalFor` verschiedene Semantik haben.

**GraphSAGE** lernt eine Aggregationsfunktion statt eines festen Vektors pro Knoten und kann dadurch auf ungesehene Knoten mit verfügbaren Merkmalen generalisieren [S18]. Das ist für neue Entitäten und Domain-Bundles interessant.

Ein GNN bleibt aber ein probabilistischer Prädiktor. Es sollte in Logos als Kandidaten-/Plausibilitätsschicht dienen, nicht als Ersatz für Clingo. Für Unsicherheit sind eigene OOD- und Kalibrierungstests nötig; Standard-MC-Dropout allein ist kein Beweis für zuverlässige Unsicherheit.

## 4. Forschung zu Kausalität

**Causal Representation Learning** ist ein aktives Forschungsproblem. Die Arbeit von Schölkopf et al. verbindet kausale Graphen mit Transfer und Generalisierung, betont aber zugleich, dass die Entdeckung geeigneter kausaler Variablen aus Rohdaten selbst ein zentrales offenes Problem ist [S19].

**NOTEARS** zeigt, dass die DAG-Strukturlernaufgabe mit einer glatten, kontinuierlichen Azyklizitätsbedingung optimiert werden kann [S20]. Das ist eine technische Methode zur Strukturlernung, aber kein Beweis, dass die aus Daten gelernte Richtung kausal richtig ist.

**DoWhy** trennt Modellierung der kausalen Annahmen, Identifikation, Schätzung und Refutation. Es unterstützt kausale Graphen, Do-Calculus, Effektschätzung, Interventionen und Counterfactuals [S21].

**causal-learn** stellt klassische und moderne Verfahren zur kausalen Struktursuche bereit, einschließlich constraint-basierter, score-basierter, funktionaler und latenter Verfahren [S22].

**Konsequenz:** Logos braucht eine ausdrückliche Trennung von:

```text
implies(A, B)      logische Folgerung
supports(A, B)     Evidenz/epistemische Unterstützung
causes(A, B)       kausale Annahme oder bestätigte Wirkung
do(A = x)         Intervention
```

Ein GNN oder Box-Embedding kann keine dieser Bedeutungen automatisch garantieren.

## 5. Bestehender Code und bestehende Daten zum Wiederverwenden

| Quelle | Nutzen für Logos | Empfehlung |
|---|---|---|
| [Reasoning Gym][S5] | Prozedurale Logik-/Graphaufgaben, verifizierbare Antworten, variable Schwierigkeit | Generator-/Verifier-Muster übernehmen; nicht blind als Weltwissen importieren |
| [RuleTaker][S24] | Deklarative Theorie- und Assertion-Generatoren; Labels über einen Theorem-Prover; positive/negative Fakten und Relationen | Generator an Logos-IR anpassen und Clingo statt Problog als Oracle verwenden |
| [FOLIO][S23] | Expertenannotierte natürliche Sprache mit FOL-Premissen, FOL-Konklusionen und Wahrheitslabels | Als Parser-/Reasoning-Benchmark und Adapter-Test nutzen; nicht direkt als KG-Schema übernehmen |
| [BoxE-Code][S25] | Referenzimplementierung und Benchmarkdaten für BoxE | Nur als Forschungsreferenz; TensorFlow 1.x und alte Abhängigkeiten machen es nicht zu einem Drop-in-Modul |
| [LTNtorch][S26] | PyTorch-Implementierung differenzierbarer FOL-/Fuzzy-Logik | Separates Experiment; nicht als exakten Ersatz für Clingo behandeln |
| [Neural Logic Machines][S27] | Referenz für tensorbasierte Regeln und induktive Generalisierung | Ideen und Tests übernehmen; Repository ist alt und nicht direkt in Logos integrieren |
| [PyTorch Geometric][S28] | R-GCN, heterogene Graphen, Sampling und GNN-Training | Erst beim GNN-Prototyp verwenden; aktuell keine neue Dependency nötig |
| [DoWhy][S29] | Kausale Graphen, Interventionen, Effekte, Refutation | Als spätere Kausal-Engine evaluieren |
| [causal-learn][S30] | Kausale Strukturentdeckung und Algorithmen | Nur Kandidaten erzeugen lassen; Ergebnisse müssen geprüft/evidenziert werden |

Die genannten Repository-Lizenzen sind nicht automatisch die Lizenz der jeweils enthaltenen Datensätze. Vor einer Distribution müssen Code-, Dataset- und Quellenlizenzen separat geprüft werden.

## 6. Konkrete Anpassung für Logos

### Phase A: Verifizierbare Datengenerierung

- Den bestehenden Clingo-Kern als Orakel behalten.
- Einen Generator nach dem Muster von RuleTaker/Reasoning Gym bauen.
- Logische Theorien, Gegenbeispiele, Ausnahmen und unbekannte Fälle programmatisch erzeugen.
- Mistral nur für natürliche Paraphrasen und Distraktoren einsetzen.
- Jede Zeile gegen Schema, Compiler und Clingo prüfen.
- Proof-Trace und Beweistiefe als Trainings-/Evaluationsdaten speichern.

### Phase B: Reale Daten

- Kanonische Fakten weiterhin in YAML/KG speichern.
- Quellen, Zeitbezug, Unsicherheit und explizites Nichtwissen erhalten.
- Neue Konzepte, Regeln und kausale Mechanismen nicht automatisch ohne Review aktivieren.
- Für FOLIO/ähnliche Daten einen Adapter schreiben, statt Logos' eingeschränktes Unary-Schema zu verbiegen.

### Phase C: Logische Geometrie

Box-Embeddings zunächst nur für:

- `SubClassOf`
- Konzept-Intersection
- explizite Disjointness
- Ontologie-Vervollständigung

Die Box-Schicht liefert Kandidaten und einen Logic-Loss. Clingo prüft die finalen diskreten Aussagen.

### Phase D: GNN

Ein kleiner R-GCN/heterogener GNN kann später den Kuzu-Graphen direkt verarbeiten. Eingangsknoten sollten Textmerkmale, Typ und gegebenenfalls Evidenzmerkmale besitzen; Kanten brauchen Richtung und Relationstyp. Der Output bleibt:

```text
(entity, predicate) → plausibility / candidate / OOD score
```

### Phase E: Kausalität

Vor kausalen Trainingsdaten muss das Modell um Variablen, Ereignisse, gerichtete Mechanismen, Interventionen und Confounder erweitert werden. DoWhy/causal-learn können zunächst offline als Adapter getestet werden. Ein akzeptiertes kausales Ergebnis braucht Quelle, Annahmen und gegebenenfalls Interventionsbeleg.

## 7. Evaluationsplan

Gesamtgenauigkeit genügt nicht. Logos sollte getrennt messen:

- syntaktische Parse-Korrektheit
- Grounding-Korrektheit
- logische Entailment-Korrektheit
- Widerspruchs- und Counterexample-Fund
- korrektes `unknown` bei fehlender Evidenz
- Beweis- und Trace-Korrektheit
- Generalisierung auf neue Entitäten, Konzepte und Domänen
- OOD-Erkennung und Kalibrierung
- Retrieval-Abdeckung je semantischer Klasse
- kausale Effekte unter `do(...)` auf bekannten Testmodellen

## Entscheidung

Die Forschung und Scale's öffentliche Arbeit unterstützen **keinen Austausch von Clingo durch ein neuronales Modell**. Sie unterstützen eine kontrollierte Hybridarchitektur:

```text
Daten + Experten + Generatoren
        ↓
verifizierbare symbolische Repräsentation
        ↓
Clingo/SCM als Prüfer
        +
Box/GNN/LTN als lernende, generalisierende Schicht
```

Für den nächsten Implementierungsschritt ist **RuleTaker-/Reasoning-Gym-artige verifizierbare Datengenerierung plus eine reale Domäne** wertvoller als sofortige Microservices, DPO oder ein großer GNN.

## Quellen

- **[S1] Scale AI, Data Engine:** https://scale.com/data-engine
- **[S2] Scale AI, Generative AI Data Engine:** https://scale.com/generative-ai-data-engine
- **[S3] Scale Labs, A Holistic Approach For Test And Evaluation Of Large Language Models:** https://labs.scale.com/papers/a-holistic-approach-for-test-and-evaluation-of-large-language-models
- **[S4] Scale Labs, REASONING GYM:** https://labs.scale.com/papers/reasoning_gym
- **[S5] Reasoning Gym, offizielles Repository:** https://github.com/open-thought/reasoning-gym
- **[S6] Scale Labs / Chan et al., Synthetic Data Strategies:** https://labs.scale.com/papers/balancing-cost-and-effectiveness-of-synthetic-data-generation-strategies-for-fine-tuning-llms ; https://arxiv.org/abs/2409.19759
- **[S7] Scale Labs / Shuieh et al., Spurious Correlations:** https://labs.scale.com/papers/robustness_spurious_correlations ; https://arxiv.org/abs/2505.05704
- **[S8] Scale Labs, SciPredict:** https://labs.scale.com/papers/scipredict ; https://arxiv.org/abs/2604.10718
- **[S9] Scale Labs, Coverage, Not Averages:** https://labs.scale.com/papers/coverage-not-averages ; https://arxiv.org/abs/2604.20763
- **[S10] Scale Labs, ResearchRubrics:** https://labs.scale.com/papers/researchrubrics
- **[S11] Scale Labs, ToolComp:** https://labs.scale.com/papers/toolcomp-a-multi-tool-reasoning-and-process-supervision-benchmark ; https://arxiv.org/abs/2501.01290
- **[S12] Xiong et al., BoxEL / Faithful Embeddings for EL++ Knowledge Bases:** https://arxiv.org/abs/2201.09919
- **[S13] Jackermeier et al., Dual Box Embeddings for EL++:** https://arxiv.org/abs/2301.11118
- **[S14] Abboud et al., BoxE:** https://arxiv.org/abs/2007.06267 ; Code: https://github.com/ralphabb/BoxE
- **[S15] Serafini & Garcez, Logic Tensor Networks:** https://arxiv.org/abs/1606.04422 ; PyTorch code: https://github.com/logictensornetworks/LTNtorch
- **[S16] Dong et al., Neural Logic Machines:** https://arxiv.org/abs/1904.11694 ; Code: https://github.com/google/neural-logic-machines
- **[S17] Schlichtkrull et al., Relational Graph Convolutional Networks:** https://arxiv.org/abs/1703.06103
- **[S18] Hamilton et al., GraphSAGE:** https://arxiv.org/abs/1706.02216
- **[S19] Schölkopf et al., Towards Causal Representation Learning:** https://arxiv.org/abs/2102.11107
- **[S20] Zheng et al., DAGs with NO TEARS:** https://arxiv.org/abs/1803.01422 ; Code: https://github.com/xunzheng/notears
- **[S21] DoWhy, offizielles Repository und Dokumentation:** https://github.com/py-why/dowhy ; https://py-why.github.io/dowhy/
- **[S22] causal-learn, offizielles Repository und Dokumentation:** https://github.com/py-why/causal-learn ; https://causal-learn.readthedocs.io/en/latest/
- **[S23] FOLIO, Yale-LILY:** https://github.com/Yale-LILY/FOLIO ; https://arxiv.org/abs/2209.00840
- **[S24] RuleTaker, Allen Institute for AI:** https://github.com/allenai/ruletaker ; https://arxiv.org/abs/2002.05867
- **[S25] BoxE-Referenzcode:** https://github.com/ralphabb/BoxE
- **[S26] LTNtorch:** https://github.com/logictensornetworks/LTNtorch
- **[S27] Neural Logic Machines Code:** https://github.com/google/neural-logic-machines
- **[S28] PyTorch Geometric:** https://github.com/pyg-team/pytorch_geometric
- **[S29] DoWhy:** https://github.com/py-why/dowhy
- **[S30] causal-learn:** https://github.com/py-why/causal-learn

## Repositorystand des Projekts zum Recherchezeitpunkt

Die bestehende Logos-Pipeline hat bereits Clingo, KuzuDB, LanceDB, YAML-Provenance, Domain-Bundles und eine sichere Candidate-Promotion. Die sinnvolle nächste Arbeit ist daher die **Daten-/Evaluationsschicht**, nicht der sofortige Austausch des symbolischen Kerns.

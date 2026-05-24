# Projektbeschreibung: Logos (Neuro-Symbolic NLU System)

**Logos** ist ein hochentwickeltes, neuro-symbolisches System zur natürlichen Sprachverarbeitung (Natural Language Understanding – NLU). Es verbindet die unumstößliche Präzision formaler, nicht-monotoner Logik (Symbolik) mit der mustererkennenden Flexibilität von neuronalen Netzen (Sub-Symbolik). 

Das primäre Ziel des Systems ist es, natürliche Sprache logisch zu *verstehen*, anstatt sie lediglich statistisch vorherzusagen. Dadurch unterscheidet sich Logos fundamental von reinen LLM-Modellen (Large Language Models), da es jede Schlussfolgerung mathematisch beweisen, nachvollziehen (Auditing) und vor Halluzinationen schützen kann.

---

## 1. Vision

Klassische KI-Modelle leiden unter zwei zentralen Schwachstellen:
1.  **Große Sprachmodelle (LLMs):** Sie sind exzellent im Umgang mit Sprache, aber sie besitzen kein echtes logisches Weltmodell. Sie halluzinieren Fakten und können komplexe, mehrstufige logische Ketten nicht deterministisch garantieren.
2.  **Klassische formale Logik (First-Order Logic):** Sie ist absolut präzise, aber extrem starr. Sie bricht zusammen, sobald sie mit Ausnahmen konfrontiert wird (z. B. führt „Alle Vögel fliegen“ + „Pinguin ist ein Vogel“ formal zu dem falschen Schluss „Pinguine fliegen“).

**Logos löst diesen Widerspruch auf, indem es drei Säulen vereint:**
*   **Nicht-monotone Logik (Defeasible Logic):** Standardregeln (Defaults) beschreiben die Welt („Vögel fliegen typischerweise“), erlauben aber explizit benannte Ausnahmen („Pinguine sind anormale Vögel bzgl. des Fliegens“).
*   **Kuratierter Knowledge Graph (KG):** Ein präzise gepflegter, versionierbarer Wissensbestand als verlässliche Source-of-Truth.
*   **Parallele Plausibilitätsprüfung (Liquid Neural Network):** Ein neuronales Netz bewertet parallel, ob eine eingegebene Prämisse strukturell zum Wissensbestand passt, und schlägt Alarm, falls die logische Prämisse dem System „musterfremd“ vorkommt.

**Das Ziel von Logos** ist ein hochgradig auditierbares Expertensystem (mit einem Zielmaßstab von 10.000 bis 1.000.000 Fakten) für sicherheitskritische Bereiche wie Medizin, Rechtsprechung, Compliance oder technische Spezifikationen, bei denen Fehler fatale Folgen haben und jede Entscheidung begründet werden muss.

---

## 2. Ablauf (Workflow)

Wenn ein Benutzer oder ein autonomer Agent eine Frage an das System stellt (z. B. *„Can pingu fly?“* oder *„Fliegt pingu?“*), durchläuft diese die folgende Pipeline:

```
    Menschliche Sprache (NL)
              │
              ▼
    ┌──────────────────┐
    │  1. M1: Parser   │ ──► NLP-Parsing & Grammatik-Matching
    └────────┬─────────┘
             │ IR (Intermediate Representation)
             ▼
    ┌──────────────────┐
    │ 2. M1: Grounder  │ ──► Symbol Grounding via Lexikon & LanceDB (Vektorsuche)
    └────────┬─────────┘
             │ Eindeutige Node-IDs im KG
             ▼
    ┌──────────────────┐
    │ 3. Konvertierung │ ──► Mapping auf logische ASP-Prädikate
    └────────┬─────────┘
             │
             ├───► [ Zweig A: Symbolische Inferenz ] ──────────┐
             │                                                 ▼
             │                                       ┌──────────────────┐
             │                                       │ 4. M2: Clingo    │
             │                                       └────────┬─────────┘
             │                                                │ Verdict & Proof-Trace
             │                                                ▼
             ├───► [ Zweig B: Neuronale Plausibilität ] ──► ┌──────────────────┐
             │                                              │ 5. LNN (LTC)     │
             │                                              └────────┬─────────┘
             │                                                       │ P(consistent) & σ
             ▼                                                       ▼
    ┌────────────────────────────────────────────────────────────────┐
    │                      6. Reconciler (Abgleich)                  │
    └────────────────────────────────┬───────────────────────────────┘
                                     │
                                     ▼
                      Strukturierte Antwort + Audit-Trace
```

### Die Phasen im Detail:

1.  **Parser (M1):** Die natürliche Frage wird analysiert und in eine standardisierte Zwischendarstellung (Intermediate Representation – IR) überführt.
2.  **Grounder (M1):** Die Freitextelemente (z. B. „pingu“, „fly“) werden eindeutigen Identifikatoren im Knowledge Graph zugeordnet (Symbol Grounding). Dies geschieht zweistufig: Zuerst per schnellem Lexikon-Abgleich und falls erfolglos, per semantischer Vektorsuche (Cosine-Ähnlichkeit) in LanceDB.
3.  **ASP-Prädikat-Konvertierung:** Die gegroundeten Symbole werden in logische Prädikate übersetzt, um sie für den automatischen Beweiser vorzubereiten.
4.  **Clingo-Inferenz (Zweig A):** Der symbolische Kern des Systems (Clingo / Answer Set Programming) führt die logische Schlussfolgerung über dem materialisierten Regel- und Faktenbestand aus. Es liefert ein deterministisches logisches Urteil (`holds=true/false`) sowie den genauen Beweispfad (Proof-Trace).
5.  **LNN-Konsistenzprüfung (Zweig B):** Parallel dazu berechnet ein **Liquid Neural Network (LNN)** – basierend auf einer kontinuierlichen Liquid Time-Constant (LTC) ODE-Architektur – einen Plausibilitätswert. Es führt einen deterministischen Random-Walk ausgehend von dem gefragten Objekt durch das KuzuDB-Graphnetzwerk aus und bewertet die Sequenz der Knoten-Embeddings. Das Modell liefert die Wahrscheinlichkeit für Konsistenz ($P(\text{consistent})$) sowie ein Unsicherheitsmaß ($\sigma$) mittels MC-Dropout.
6.  **Reconciliation (Reconciler):** Die Ergebnisse aus Clingo und dem LNN werden abgeglichen. Stimmen beide überein, gilt das Urteil als abgesichert (`agreement`). Widersprechen sie sich (z. B. Clingo beweist logisch „ja“, aber das LNN schlägt Alarm, weil das Muster strukturell extrem ungewöhnlich für die Entität ist), wird ein `disagreement`-Flag gesetzt, um eine menschliche Prüfung anzustoßen.

---

## 3. Technologie-Stack (Tech Stack)

Der Tech Stack von Logos ist so konzipiert, dass er modular, extrem performant und ohne unnötigen Overhead lokal ausgeführt werden kann.

*   **Dependency Management:** **uv** (Astral). Ermöglicht blitzschnelle, reproduzierbare Virtualenvs und ein präzises Management optionaler Abhängigkeiten (z. B. kann der symbolische Kern komplett ohne PyTorch/LNN-Zusatz installiert werden).
*   **Symbolischer Kern & Inferenz:** **Clingo (Potassco / ASP)**. Ein hochgradig optimierter Solver für Answer Set Programming, der nicht-monotones Schließen über Negation-as-Failure (`not ab_marker`) ermöglicht.
*   **Knowledge Graph (Struktur):** **KuzuDB**. Eine extrem schnelle, in-process (Single-File) Graphdatenbank, optimiert für strukturierte Graph-Abfragen (Cypher) und topologische Pfadanalysen (Random Walks).
*   **Vektorsuche & Grounding:** **LanceDB**. Ein eingebetteter, hochperformanter Vektordaten-Index zur schnellen Speicherung und Abfrage semantischer Embeddings.
*   **Embeddings:** **FastEmbed (Qdrant)** unter Verwendung des Modells `BGE-small-en-v1.5` via ONNX-Runtime. Dadurch werden für die Core-Bibliotheken keine schweren PyTorch-Ressourcen benötigt.
*   **Neuronales Plausibilitäts-Netzwerk:** **PyTorch** & **ncps (Neural Circuit Policies)**. Implementierung einer Liquid Time-Constant (LTC) RNN-Zelle mit nur 32 biologisch inspirierten, spärlich verschalteten Neuronen. Zur robusten Unsicherheitsbewertung wird Monte-Carlo (MC) Dropout verwendet (20 Forward-Passes bei der Inferenz).
*   **Daten- & Schema-Validierung:** **Pydantic** & **PyYAML**. Der Wissensschatz (Ontologie, Fakten, Regeln) ist als menschenlesbares, in Git diff- und versionierbares YAML organisiert und wird beim Build-Vorgang strikt validiert.
*   **Schnittstellen:** **Model Context Protocol (MCP)** von Anthropic (FastMCP). Exponiert Logos als Agenten-Schnittstelle mit 6 Tools, damit LLM-Agenten den Knowledge Graph interaktiv abfragen und manipulieren können.

---

## 4. Kernfunktionen (Features)

Das System verfügt in seiner aktuellen Version über folgende funktionale Komponenten:

### A. Modularer Knowledge Graph (M3)
*   **Kompilierungsschritt (`m3.build`):** Liest die dezentralen YAML-Dateien (Konzepte, Properties, Fakten, Regeln) ein und übersetzt sie in optimierte Indizes (ASP-Programm, Kuzu-Graph, Lance-Vektoren).
*   **Round-Trip-Verifizierung (`m3.verify`):** Automatisierter Testlauf, der nach jedem Build sicherstellt, dass die logischen Invarianten des Systems (wie das Pinguin-Dilemma) unbeschädigt sind.

### B. Semantischer Parser & Grounder (M1)
*   Robuste Extraktion von Subjekt, Prädikat und Negation aus natürlicher Sprache.
*   Heuristische Erkennung von strikten universellen Regeln („All X are Y“) vs. anfechtbaren Standardregeln („X typically Z“).
*   Zweistufiges Grounding, das Pluralformen auflöst und bei Unklarheiten die top-k semantisch nächsten Alternativen vorschlägt.

### C. Paralleles Plausibilitätssignal (LNN)
*   BFS-basierte Generierung von topologischen Random-Walks aus der Perspektive einzelner Entitäten.
*   Gezieltes Training des Netzwerks mit "Hard Negatives" (Gegenbeispielen, die logisch blockiert sind, aber strukturell ähnlich aussehen), was zu einem extrem präzisen Plausibilitätsgefühl führt.
*   Kalibrierte Unsicherheits-Schätzung ($\sigma$): Erkennt, ob das LNN eine verlässliche Aussage treffen kann oder sich außerhalb seiner gelernten Verteilung befindet (`uncertain`).

### D. Agent-Ready MCP Server
Exponiert sechs mächtige Werkzeuge direkt für KI-Agenten:
1.  `search_kg`: Semantische Suche über Konzepte, Regeln und Entitäten.
2.  `get_node`: Strukturierte Vollansicht aller Metadaten eines spezifischen Knotens.
3.  `list_concepts`: Dynamischer Abruf der aktuellen Konzept-Taxonomie.
4.  `list_rules`: Übersicht über alle aktiven Default-Regeln und bekannten Ausnahmen.
5.  `query`: Direkte Durchführung einer defeasible Clingo-Inferenz mit verständlicher, natürlicher Begründung.
6.  `query_cypher`: Direktes Senden von schreibgeschützten Cypher-Abfragen an die KuzuDB.

---

## 5. Einschränkungen (Limitations)

Obwohl Logos architektonisch extrem stabil ist, besitzt die aktuelle Version (V1) einige funktionale Einschränkungen:

1.  **Regex-basiertes Parsing (M1 V1):** Der semantische Parser basiert auf vordefinierten regulären Ausdrücken und Vorlagen (Templates). Komplex verschachtelte Nebensätze oder stark abweichende Satzstrukturen können derzeit nicht geparst werden.
2.  **LNN Generalisierungs-Engpass:** Die aktuelle Trainingsmenge ist sehr klein (~30 Entitäten, ~60 Samples). Das Modell overfittet planmäßig perfekt auf diese Daten (was als Smoke-Test für die Pipeline dient), besitzt jedoch derzeit noch keine ausreichende Repräsentationskraft für weitreichende Generalisierung in völlig unbekannten Domänen.
3.  **Read-Only Datenbanken nach Build:** KuzuDB und LanceDB sind nach dem Kompilierungsvorgang statisch. Neue Fakten können nicht ad hoc im laufenden Betrieb "eingeschrieben" werden, sondern erfordern ein erneutes Ausführen von `m3.build`.
4.  **Englisch-Deutsches Sprachgemisch:** Der Kern ist primär auf Englisch ausgelegt. Deutsche Fragen werden durch einfache Wörterbücher im Orchestrator temporär übersetzt. Das führt bei komplexeren deutschen Fachbegriffen zu Übersetzungsfehlern beim Grounding.

---

## 6. Aussichten (Future Outlook)

Für die zukünftige Evolution des Logos-Projekts sind folgende Upgrades geplant:

*   **LLM-basiertes Parsing (M1 V2):** Ablösung des Regex-Parsers durch ein spezialisiertes, kompaktes LLM (z. B. Llama-3-8B oder Phi-3) mit **Constrained Decoding** (unter Verwendung von Bibliotheken wie Outlines oder SGLang). Dies ermöglicht die Übersetzung von freiem, unstrukturiertem Text in das präzise IR-Pydantic-Schema mit einer Trefferquote von nahezu 100 %.
*   **Maxime & Kontrafaktisches Denken (M4):** Einführung einer übergeordneten Axiom-Ebene ("Maxime") für unumstößliche Naturgesetze oder regulatorische Leitplanken, die selbst durch widersprüchliche KG-Einträge niemals verletzt werden dürfen. Ergänzung eines "Reflection Modes", der hypothetische ("Was-wäre-wenn") Fragen bewerten kann.
*   **Skalierung und OOD-LNN-Evaluierung:** Skalierung des Knowledge Graphs auf Tausende Entitäten und systematische Aufteilung des Graphen in separate Sub-Domänen. Dadurch kann die Out-of-Distribution (OOD) Robustheit des Liquid Neural Networks trainiert und evaluiert werden.
*   **Active Learning Loop:** Wenn das LNN ein hohes Unsicherheitssignal ($\sigma$) ausgibt oder ein `disagreement` mit Clingo auftritt, wird dieser Fall automatisch isoliert und dem menschlichen Kurator zur Bereinigung oder zum Re-Training vorgelegt (Human-in-the-Loop).

---

## 7. Handlungsempfehlungen (Roadmap & Next Steps)

Um das Potenzial von Logos in konkreten Anwendungen zu nutzen, wird folgende Roadmap empfohlen:

### Phase 1: Robustes Sprachparsing etablieren
*   **Aktion:** Ersetzen Sie den Template-Parser durch einen LLM-Call (z. B. via lokalem Ollama-Server oder OpenAI API), der die Eingabe strukturiert als JSON ausgibt, das direkt in die Pydantic-Klassen von `m1/ir.py` validiert wird. Dadurch wird das System sofort alltagstauglich für komplexe Sprache.

### Phase 2: Skalierung der Domäne
*   **Aktion:** Überführen Sie Logos von der "Tierwelt-Taxonomie" (Pinguine, Sperlinge) in eine echte industrielle Domäne, z. B. **IT-Sicherheitsrichtlinien**, **medizinische Diagnosepfade** oder **Vertrags-Compliance**. Erstellen Sie dazu die entsprechenden YAML-Dateien in `ontology/` und `rules/`.

### Phase 3: Persistierung & Kontinuierliches LNN-Training
*   **Aktion:** Erweitern Sie `lnn/train.py`, um das trainierte Modell mittels `torch.save(model.state_dict(), ...)` zu speichern, und laden Sie dieses im Orchestrator in `pipeline.py` dynamisch. Implementieren Sie einen asynchronen Cronjob (z. B. via Celery), der nach jedem Git-Commit auf dem Wissensbestand das LNN im Hintergrund neu trainiert.

### Phase 4: Praktischer Einsatz im Agenten-Verbund
*   **Aktion:** Registrieren Sie den MCP-Server lokal in Ihrem AI-Editor (Cursor, Claude Code oder VS Code). Lassen Sie Ihre Entwicklungs- und Recherche-Agenten direkt auf dem strukturierten Fachwissen aufbauen. Sie werden feststellen, wie präzise die Agenten auf Basis der Werkzeuge `query` und `search_kg` fehlerfreie Antworten formulieren können.

---
*Dokumenten-Status: Freigegeben*  
*Datum: 24. Mai 2026*

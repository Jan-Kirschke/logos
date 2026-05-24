# Implementierungsplan: Das Autonome Neuro-Symbolische Wissenssystem (Logos V2)

Dieser Meilensteinplan beschreibt die schrittweise technische Implementierung der drei fortgeschrittenen Ausbaustufen für das **Logos**-Projekt:
1.  **Dynamische Reputations-Engine & Versionierung** (Source Trust Score - STS)
2.  **Konfliktlösung in Clingo via Weak Constraints** (Gewichtete Inferenz)
3.  **LNN-Feature-Erweiterung** (Einspeisung der Quellenglaubwürdigkeit)
4.  **Autonomer Investigative Search Agent** (Selbstständige Wahrheitsrecherche)

---

## Architektur-Übersicht (Daten- & Kontrollfluss)

```
 [ Roh-Input / Neues Fact ] ──► [ M1: Grounder ]
                                       │
                                       ▼
                         ┌───────────────────────────┐
                         │   M3: SourceEvaluator     │ ◄── [ Google Scholar / Web APIs ]
                         └─────────────┬─────────────┘
                                       │ Berechnet Source Trust Score (STS)
                                       ▼
                       [ Neues Fact + STS-Gewicht ]
                                       │
            ┌──────────────────────────┴──────────────────────────┐
            ▼ (Symbolischer Pfad)                                 ▼ (Neuronaler Pfad)
┌──────────────────────────────────────┐               ┌──────────────────────────────────────┐
│  M2: Clingo + Weak Constraints       │               │  LNN: LTC-Klassifikator              │
│  (Löst Widersprüche über Gewichte)   │               │  (Erhält Vektoren + STS-Features)    │
└──────────────────┬───────────────────┘               └──────────────────┬───────────────────┘
                   │ holds + reason                                       │ P(consistent) & σ
                   ▼                                                      ▼
┌─────────────────────────────────────────────────────────────────────────────────────────────┐
│                                   Orchestrator Reconciler                                   │
└──────────────────────────────────────────────┬──────────────────────────────────────────────┘
                                               │
                                               ├────────────────────────┐
                                               ▼ (Normalfall: OK)       ▼ (Anomalie / Konflikt)
                                          [ Freigabe ]        ┌────────────────────────┐
                                                              │  Investigative Agent   │
                                                              └──────────┬─────────────┘
                                                                         │ Autonome Suche
                                                                         ▼
                                                              [ Fakt-Korrektur / `ab_` ]
```

---

## Meilenstein 1: Dynamic Source Trust Score & Versioning

### 1.1 Datenmodell-Erweiterung (`m3/schema.py`)
Wir erweitern das Pydantic-Schema, um versionierte Quellen und gewichtete Fakten zu deklarieren.

```python
# In m3/schema.py ergänzen:

from pydantic import BaseModel, Field, HttpUrl
from typing import List, Optional, Dict

class SourceMetrics(BaseModel):
    citations: int = 0
    impact_factor: float = 0.0
    domain_authority: int = 0
    peer_reviewed: bool = False

class Source(BaseModel):
    id: str  # z. B. source_scholar_attention_2017
    type: str  # academic_paper, preprint, manual, blog, social_media
    url: Optional[str] = None
    title: str
    authors: List[str]
    venue: Optional[str] = None
    publish_date: str
    retrieved_date: str
    version: str = "1.0.0"
    metrics: SourceMetrics = Field(default_factory=SourceMetrics)

class WeightedPropertyAssertion(BaseModel):
    property: str
    value: bool
    source_ref: str
    source_version: str = "1.0.0"
    sts_cache: Optional[float] = None  # Cache für berechneten Trust-Score
```

### 1.2 Die Reputations-Engine (`m3/reputation.py`)
Wir implementieren die Klasse `SourceEvaluator`, die den normierten Score $S \in [0.0, 1.0]$ mathematisch berechnet.

```python
# Neue Datei: m3/reputation.py
import math
from datetime import datetime
from .schema import Source

class SourceEvaluator:
    def __init__(self, citation_saturation_k: int = 500, time_decay_lambda: float = 0.05):
        self.k = citation_saturation_k
        self.lam = time_decay_lambda

        # Gewichte der einzelnen Dimensionen (Summe = 1.0)
        self.w_type = 0.4
        self.w_cite = 0.3
        self.w_time = 0.1
        self.w_auth = 0.2

    def calculate_sts(self, source: Source) -> float:
        # 1. Kanaltyp-Basiswert (T_type)
        type_scores = {
            "academic_paper": 1.0,
            "manual": 0.8,
            "preprint": 0.7,
            "blog": 0.4,
            "social_media": 0.1
        }
        t_type = type_scores.get(source.type.lower(), 0.1)

        # 2. Zitations-Sättigungswert (C_cite)
        citations = source.metrics.citations
        if citations <= 0:
            c_cite = 0.0
        else:
            c_cite = min(1.0, math.log(1 + citations) / math.log(1 + self.k))

        # 3. Aktualitäts-Faktor (R_time)
        try:
            pub_year = datetime.strptime(source.publish_date, "%Y-%m-%d").year
        except ValueError:
            pub_year = datetime.now().year
        
        age_years = max(0, datetime.now().year - pub_year)
        r_time = math.exp(-self.lam * age_years)

        # 4. Autoren- / Domain-Autorität (A_auth)
        if source.type == "academic_paper":
            # Bei Papern nutzen wir den Impact Factor (normiert auf max 20)
            a_auth = min(1.0, source.metrics.impact_factor / 20.0)
        else:
            # Bei Webseiten nutzen wir die Domain Authority (0 - 100)
            a_auth = source.metrics.domain_authority / 100.0

        # Gesamt-Score berechnen
        sts = (self.w_type * t_type + 
               self.w_cite * c_cite + 
               self.w_time * r_time + 
               self.w_auth * a_auth)
        
        return round(max(0.01, min(1.0, sts)), 3)
```

---

## Meilenstein 2: Clingo-Konfliktlösung via Weak Constraints

Wir konfigurieren Clingo so, dass logische Konflikte (z. B. widersprüchliche Eigenschaften von zwei verschiedenen Quellen) über die Gewichte des Source Trust Scores (STS) aufgelöst werden.

### 2.1 ASP-Materialisierung anpassen (`m3/build_asp.py`)
Der Materializer übersetzt den STS-Wert ($0.0 - 1.0$) in ein ganzzahliges Gewicht ($1 - 100$) für Clingo.

```python
# In m3/build_asp.py anpassen:

def convert_sts_to_weight(sts: float) -> int:
    return int(sts * 100)

# Generierung von gewichteten Fakten in der LP-Datei:
# Anstatt: has_property(tweety, fly).
# Schreiben wir: holds(has_property, tweety, fly, Weight).

def generate_weighted_fact(entity_id: str, prop_id: str, value: bool, weight: int) -> str:
    pred = f"has_{prop_id}" if value else f"lacks_{prop_id}"
    return f"holds({pred}, {entity_id}, {weight}).\n"
```

### 2.2 Die Optimierungs-Regeln in der ASP-Axiomen-Schnittstelle
Wir fügen der globalen `rules.lp` (oder der generierten Axiom-Sektion) schwache Bedingungen (Weak Constraints) hinzu:

```prolog
% Axiom: holds(P, X) ist wahr, wenn es holds(P, X, Weight) gibt und das System sich dafür entscheidet.
% Wir erlauben Clingo, für jede Eigenschaft zu entscheiden, ob sie gilt (holds) oder nicht gilt (-holds).
{ holds(P, X) } :- holds(P, X, W).
{ -holds(P, X) } :- holds(neg_P, X, W).

% Axiom: Eine Eigenschaft und ihre Negation können niemals gleichzeitig gelten! (Harter Widerspruch)
:- holds(P, X), -holds(P, X).

% WEAK CONSTRAINT: Maximiere das Gesamtgewicht der akzeptierten Aussagen.
% Das bedeutet: Clingo wird "bestraft", wenn es eine Behauptung NICHT akzeptiert.
% Die Strafe entspricht genau dem Gewicht (W) der Quelle.
% Clingo minimiert die Summe aller Strafen, wählt also immer die stärkere Quelle!
:~ holds(P, X, W), not holds(P, X). [W, P, X]
:~ holds(neg_P, X, W), not -holds(P, X). [W, P, X]
```

---

## Meilenstein 3: LNN/LTC Feature-Erweiterung mit STS

Damit das Liquid Neural Network (LNN) versteht, dass Strukturen, die auf fragwürdigen Quellen basieren, unzuverlässiger sind, übergeben wir den STS-Score als Teil des Eingabevektors.

### 3.1 Anpassung des Datasets (`lnn/dataset.py` & `lnn/inference.py`)
Wir erweitern die Dimension des Eingabe-Tensors von 384 auf 385.

```python
# In lnn/dataset.py (und analog in lnn/inference.py) anpassen:

# Bisher: Tensor der Form (B, T, 384)
# Jetzt: Tensor der Form (B, T, 385)

# Beim Erstellen der Sequenz für jeden Knoten im Random Walk:
# 1. Hole FastEmbed-Vektor (384)
# 2. Hole den STS-Wert (float) des Knotens aus dem KG (Falls kein STS vorhanden, Standard = 1.0)
# 3. Concatenate beide Werte:

import torch
import numpy as np

def build_node_vector(embedding_384: np.ndarray, sts_value: float) -> torch.Tensor:
    vector_384 = torch.tensor(embedding_384, dtype=torch.float32)
    vector_sts = torch.tensor([sts_value], dtype=torch.float32)
    return torch.cat([vector_384, vector_sts], dim=0)  # Dimension = 385
```

### 3.2 Anpassung der LTC-Modellkonfiguration (`lnn/model.py`)
```python
# In lnn/model.py:

@dataclass(frozen=True)
class ModelConfig:
    input_dim: int = 385       # Von 384 auf 385 erhöht, um STS aufzunehmen
    projected_dim: int = 64
    units: int = 32            # 32 Neuronen reichen weiterhin völlig aus!
    output_size: int = 16
    dropout: float = 0.25
    mc_passes: int = 20
```

---

## Meilenstein 4: Autonomer Investigative Search Agent

Dies ist der Herzschlag der autonomen Schleife. Der Agent schaltet sich ein, wenn das LNN eine Anomalie spürt oder Clingo auf einen logischen Widerspruch stößt.

### 4.1 Der Trigger-Mechanismus im Orchestrator (`orchestrator/pipeline.py`)
```python
# In orchestrator/pipeline.py anpassen:

def ask(self, question: str) -> Answer:
    answer = super().ask(question)  # Führt normalen Parse -> Ground -> Clingo -> LNN aus
    
    # Kriterien für das Auslösen des Search Agents:
    # 1. Clingo meldet einen harten Widerspruch (unsatisfiable / ungrounded)
    # 2. Das LNN meldet ein Disagreement oder extrem hohe Unsicherheit (sigma >= 0.1)
    
    if (answer.verdict.flag in ["disagreement", "uncertain"] or 
        not answer.verdict.clingo_verdict):
        
        # Anomalie erkannt! Starte den Agenten zur Überprüfung
        self.trigger_investigative_agent(answer)
        
    return answer
```

### 4.2 Der Search Agent (`orchestrator/agent.py`)
Der Agent verwendet Suchmaschinen und LLMs, um die Wahrheit autonom zu verifizieren.

```python
# Neue Datei: orchestrator/agent.py
import os
import requests
from typing import List, Dict
from m3.schema import Source, SourceMetrics

class InvestigativeAgent:
    def __init__(self, trust_threshold: float = 0.80):
        self.trust_threshold = trust_threshold
        self.serper_api_key = os.getenv("SERPER_API_KEY")

    def investigate(self, entity_id: str, predicate: str, context_reason: str) -> bool:
        """
        Gibt True zurück, wenn die Anomalie eine bestätigte, valide Ausnahme ist,
        andernfalls False (wenn es ein Datenfehler war).
        """
        # 1. Suchanfrage formulieren
        query = f"\"{entity_id}\" \"{predicate}\" manual specification citation"
        print(f"[Agent] Starte Recherche für Query: {query}")

        # 2. Google / Scholar Suche ausführen (via Serper API)
        search_results = self._call_search_api(query)

        # 3. Webseiten crawlen und durch LLM analysieren lassen
        best_source, fact_confirmed, quote = self._analyze_results_with_llm(
            search_results, entity_id, predicate, context_reason
        )

        if fact_confirmed and best_source:
            # Berechne STS für die gefundene Quelle
            from m3.reputation import SourceEvaluator
            evaluator = SourceEvaluator()
            sts = evaluator.calculate_sts(best_source)
            print(f"[Agent] Quelle verifiziert. STS = {sts}")

            if sts >= self.trust_threshold:
                # 4. Fakt als vertrauenswürdig einstufen und in den KG schreiben!
                self._write_to_kg(entity_id, predicate, best_source, quote)
                return True
                
        print("[Agent] Fakt konnte nicht zweifelsfrei verifiziert werden. Verworfen.")
        return False

    def _call_search_api(self, query: str) -> List[Dict]:
        # Aufruf von Serper / Brave Search API zur Quellensuche
        # ... API-Call-Logik ...
        return []

    def _analyze_results_with_llm(self, results: List[Dict], entity: str, pred: str, reason: str):
        # LLM-Analyse der Suchtreffer zur Verifizierung des Fakts und Metadaten-Extraktion
        # ... LLM-Prompting-Logik ...
        # Gibt ein Source-Objekt, einen Boolean (confirmed) und das Zitat zurück
        return None, False, ""

    def _write_to_kg(self, entity_id: str, predicate: str, source: Source, quote: str):
        # Schreibt die Quelle in ontology/sources.yaml 
        # und das Fact inklusive `abnormalFor` in facts/
        # ... Schreib- und Synchronisierungs-Logik ...
        pass
```

### 4.3 Die Auto-Sync-Schleife (Rebuild & Re-Train)
Wenn der Agent den Knowledge Graph erfolgreich erweitert hat, triggert das System autonom ein Update der Datenbanken und des neuronalen Netzes:

```python
import subprocess

def auto_rebuild_and_train():
    print("[System] Führe automatischen Knowledge Graph Rebuild aus...")
    subprocess.run(["uv", "run", "python", "-m", "m3.build"])
    
    print("[System] Verifiziere logische Invarianten...")
    subprocess.run(["uv", "run", "python", "-m", "m3.verify"])
    
    print("[System] Re-trainiere das Liquid Neural Network auf den neuen Daten...")
    subprocess.run(["uv", "run", "python", "-m", "lnn.smoketest"])
    print("[System] Update-Vorgang abgeschlossen. Logos ist wieder bereit.")
```

---

## Zeit- und Meilenstein-Planung (Grob)

*   **Woche 1 (Fokus: Meilenstein 1):** Erweiterung des Pydantic-Schemas, Implementierung des `SourceEvaluator` und manuelle Definition erster Scholar-Quellen in `ontology/sources.yaml`.
*   **Woche 2 (Fokus: Meilenstein 2):** Umstellung von `build_asp.py` auf gewichtete `holds/3` Fakten. Einpflege der Weak Constraints in Clingo und Testen der automatischen Widerspruchsauflösung anhand widersprüchlicher Dummy-Quellen.
*   **Woche 3 (Fokus: Meilenstein 3):** Erweiterung der Tensor-Erstellung im Dataset von 384 auf 385 Dimensionen. Anpassung der LTC-Modellkonfiguration und Validierung, dass das Training (Overfit-Smoke-Test) mit dem neuen Feature sauber durchläuft.
*   **Woche 4 (Fokus: Meilenstein 4):** Implementierung der Search-Agenten-Klasse. Anbindung an Serper/Brave API. Erstellung des LLM-Verifizierungsprompts. Schreiben der automatischen Rebuild- und Re-Train-Skripte. End-to-End-Test der autonomen Schleife.

---
*Erstellt am: 24. Mai 2026*  
*Status: Bereit für die Implementierung (Build-Modus aktiv)*

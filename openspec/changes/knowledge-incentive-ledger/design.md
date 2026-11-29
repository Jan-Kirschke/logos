## Context

Logos besitzt bereits Kandidaten-YAML, PromotionPolicy, DecisionBatch/ReviewDecision, ResearchAttempt-Historie und auditierbare Laufberichte. Diese Mechanismen entscheiden, ob Wissen aktiv wird, bilden aber noch keinen separaten Beitrags-/Reward-Ledger. Der neue Ledger darf den aktiven KG und die Wahrheitssicht nicht ersetzen oder indirekt durch ein Belohnungssignal überschreiben.

## Goals / Non-Goals

**Goals:**

- Beiträge und Reward-Events neben dem KG versioniert und idempotent speichern.
- Qualitätsfaktoren nachvollziehbar berechnen und im Dry-run simulieren.
- Recherchepriorität mit erwarteter Evidenzlücke und Wissensnutzen ergänzen.
- Anti-Gaming, Quellenrückzug und Stabilitätsnachprüfung abbilden.
- Zunächst nur lokale Punkte-/Reward-Einheiten ohne Echtgeld oder externe Wallets verwenden.

**Non-Goals:**

- Kein Token, keine Blockchain, keine Auszahlung und kein marktplatzartiges Bewertungssystem.
- Kein Reward, der automatisch `confirmed` erzeugt oder einen Konflikt ersetzt.
- Keine personenbezogene öffentliche Rangliste ohne ausdrückliche Anonymisierung.
- Keine verteilte Ledger- oder Event-Sourcing-Infrastruktur.

## Decisions

### 1. Separater Ledger statt KG-Felder

Reward- und Beitragsereignisse liegen in einem separaten, versionierten Ledger. KG-Assertions bleiben ausschließlich fachliche Wahrheitssicht; Ledger-Einträge referenzieren Assertion-, Candidate-, Evidence-, Batch- und Versions-IDs. Dadurch kann ein Reward zurückgestellt oder neu bewertet werden, ohne historische Wissensdaten zu mutieren.

**Alternative:** Reward direkt an Assertionen speichern. Das vermischt Beitragsökonomie mit fachlicher Provenienz und erschwert Rücknahme.

### 2. Ereignisse und Settlement trennen

Ein Beitrag erzeugt zunächst ein unveränderliches `ContributionEvent`. Ein separater `RewardSettlement` entscheidet mit Policy-Version, Faktoren und Zeitstempel über `preview`, `eligible`, `settled`, `held` oder `reversed`. Idempotenz erfolgt über einen stabilen Event-/Settlement-Key.

**Alternative:** Einen laufenden Saldo direkt aktualisieren. Das wäre bei Wiederholungen, Quellenrückzug und Recovery nicht sicher nachvollziehbar.

### 3. Qualitätsfaktoren mit Obergrenzen

Der Score setzt sich aus begrenzten, getrennten Faktoren zusammen: neue Entität/Relation, unabhängige qualifizierte Evidenz, Konfliktklärung, Wiederverwendung im Folgezyklus und Stabilität nach einer Prüfperiode. Doppelte Werke, gemeinsame Ursprünge, synthetische Quellen, Selbstreferenzen und ungeprüfte Kandidaten liefern keinen settled Qualitätsbeitrag. Jede Komponente und Obergrenze wird im Bericht ausgegeben.

**Alternative:** Ein einziger Gesamtwert aus LLM-Konfidenz oder Quellen-Score. Das wäre leicht zu manipulieren und würde Unsicherheit mit Wahrheit verwechseln.

### 4. Priorisierung ohne Wahrheitsmacht

Die Recherchefront kann offene Reward-Aufgaben und erwarteten Informationsgewinn als Tie-Breaker verwenden. Die Auswahl darf keine fachlichen Gültigkeits- oder Promotionsentscheidungen treffen. Ein hoher Reward darf weder einen Konflikt lösen noch ein fehlendes Peer-Review ersetzen.

**Alternative:** Reward als Trainingslabel oder automatisches Promotion-Signal verwenden. Das würde Goodhart-Effekte direkt in die Wahrheitsschicht einführen.

### 5. Datenschutz und externe Identitäten

Beitragende erhalten stabile interne IDs oder ausdrücklich freigegebene öffentliche Aliaswerte. Private Notizen und Zugangsdaten bleiben außerhalb exportierbarer Berichte. Das System veröffentlicht keine Salden, solange kein separates Datenschutz-/Produktdesign existiert.

## Risks / Trade-offs

- **Anreizoptimierung erzeugt Gaming-Druck** → Settled Rewards nur für überprüfte Evidenz, Duplikatprüfung, Obergrenzen und mögliche Reversal-Events.
- **Qualitätsfaktoren wirken subjektiv** → Jede Komponente versionieren, im Bericht erklären und zunächst nur als Forschungsmetrik verwenden.
- **Stabilitätsprüfung verzögert Rewards** → `held`/`eligible` sichtbar machen statt vorzeitig auszuzahlen.
- **Mehr Ledgerdaten erhöhen Wartungsaufwand** → YAML/JSONL im lokalen Single-Writer-Modell wiederverwenden; keine neue Datenbank.

## Migration Plan

1. Ledger-Schema und migrationsfreie Vorschau für vorhandene Kandidaten-/Promotion-Events einführen.
2. Bestehende Kandidaten nicht nachträglich mit erfundenen Rewards versehen; nur neue Ereignisse ab Aktivierungszeitpunkt erfassen.
3. Dry-run-Settlement und Anti-Gaming-Tests mit Wiederholung, Quellenrückzug und Konflikten ausführen.
4. Recherchepriorisierung erst nach bestandener Ledger-Abnahme aktivieren.
5. Zunächst nur interne Pilotberichte erzeugen; öffentliche Rankings oder externe Auszahlungen bleiben deaktiviert.

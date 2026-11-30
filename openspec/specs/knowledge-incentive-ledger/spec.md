# knowledge-incentive-ledger Specification

## Purpose

Diese Fähigkeit macht Beiträge zur evidenzbasierten Erweiterung des Logos-Wissens messbar und fair priorisierbar. Sie trennt Rechercheanreiz und Wissenswahrheit, damit Belohnungen keine ungeprüften oder künstlich erzeugten Fakten fördern.

## Requirements

### Requirement: Auditierbarer Beitrags- und Reward-Ledger

Das System SHALL Beiträge, Rechercheaufträge, Kandidaten, Evidenzmengen, Wissensversionen und daraus entstandene Reward-Events unveränderlich referenzierbar speichern. Jeder Reward SHALL Beitrag, Auslöser, Policy-Version, Bewertungszeitpunkt und Settlement-Status enthalten. Ein Reward-Event SHALL ohne zugehörige Kandidaten-/Evidenzreferenzen nicht gültig sein.

#### Scenario: Belegter Beitrag wird protokolliert
- **WHEN** ein Beitrag einen Kandidaten mit verifizierter Evidenz erzeugt oder verbessert
- **THEN** wird ein auditierbares Event mit Kandidaten-ID, Evidenz-IDs und Ausgangs-/Ergebnisversion gespeichert

#### Scenario: Reward-Event ohne Beleg
- **WHEN** ein Aufrufer einen Reward ohne überprüfbare Kandidaten- oder Evidenzreferenz einreichen möchte
- **THEN** weist das System das Event zurück und verändert weder KG noch Reward-Saldo

### Requirement: Qualitätsbewertung getrennt von Wahrheit

Das System SHALL Reward-Scores aus getrennten, erklärbaren Faktoren wie Neuheit, Quellenqualität, Unabhängigkeit, Konfliktauflösung, Wiederverwendung und Stabilität berechnen. Reward-Scores SHALL weder `truth_status`, Promotion-Policy, Review-Entscheidung noch Evidenzgewichtung überschreiben. Eine hohe LLM-Konfidenz oder große Claim-Menge SHALL allein keinen Reward erzeugen.

#### Scenario: Neuer unabhängiger Beleg
- **WHEN** ein neuer Beleg eine bestehende Aussage mit unabhängigem Ursprung ergänzt
- **THEN** kann der Beitrag einen erklärten Evidenz-/Neuheitsbeitrag erhalten, ohne die Wahrheitssicht direkt zu ändern

#### Scenario: Hohe Modellkonfidenz ohne Quelle
- **WHEN** ein Modell einen Kandidaten mit hoher Konfidenz, aber ohne verifizierten Beleg liefert
- **THEN** erhält der Beitrag keinen Qualitätsreward und bleibt außerhalb automatischer Übernahme

### Requirement: Anti-Gaming und Idempotenz

Das System SHALL Dubletten, gleiche Publikationsursprünge, Selbstreferenzen, künstliche Quellen, wiederholte Einreichungen und gegenseitige Selbstbelohnung erkennen und begrenzen. Ein bereits abgerechnetes Event SHALL bei Wiederholung keinen zweiten Reward erzeugen. Quellenrückzug, Revision oder nachträglich erkannter Konflikt SHALL offene oder noch nicht endgültig abgeglichene Rewards erneut prüfbar machen.

#### Scenario: Doppelte Evidenz
- **WHEN** derselbe Beitrag oder dieselbe Publikationsversion erneut eingereicht wird
- **THEN** bleibt der Settlement-Stand unverändert und es entsteht kein zusätzlicher Reward

#### Scenario: Zurückgezogene Quelle
- **WHEN** eine Quelle nach der Reward-Berechnung verifiziert zurückgezogen wird
- **THEN** wird der betroffene Reward markiert und nicht als dauerhaft verdienter Qualitätsbeitrag ausgegeben

### Requirement: Sichere Reward-Abrechnung

Ein Reward SHALL erst nach der für seinen Typ erforderlichen Promotion-, Review- oder Stabilitätsbedingung auf `settled` gesetzt werden. Vorschau und Simulation SHALL alle Reward-Events berechnen können, ohne Ledger, Kandidaten, KG, Indizes oder externe Salden zu verändern. Settlement SHALL lokale Budgets und Obergrenzen pro Beitrag, Quelle, Agent und Lauf einhalten.

#### Scenario: Vorschau eines möglichen Rewards
- **WHEN** ein Benutzer einen Dry-run für einen Beitrag ausführt
- **THEN** zeigt das System Faktoren, erwarteten Reward und Blockierungsgründe, ohne einen Settlement-Eintrag zu schreiben

#### Scenario: Beitrag bleibt zur Prüfung zurückgestellt
- **WHEN** ein Kandidat wegen Konflikt oder fehlender Unabhängigkeit `needs_review` bleibt
- **THEN** kann er höchstens einen sichtbaren Vorschau-/Aufwandsstatus erhalten, aber keinen settled Qualitätsreward

### Requirement: Incentives beeinflussen nur Recherchepriorität

Das System MAY offene Rechercheaufträge nach erwartetem Wissensnutzen, ungelösten Konflikten, Evidenzlücken und ausstehenden Reward-Aufgaben priorisieren. Diese Priorisierung SHALL die fachlichen Quellen-, Konflikt-, Ontologie- und Promotionsgates unverändert verwenden. Reward-Signale SHALL keine niedrige Evidenzqualität in eine Freigabe umwandeln.

#### Scenario: Offene Aufgabe mit hohem erwarteten Wissensnutzen
- **WHEN** eine offene Entität-/Relationsaufgabe eine große Evidenzlücke und einen begrenzten Reward-Typ besitzt
- **THEN** kann sie vor weniger nützlichen Aufgaben recherchiert werden, ohne automatische Wahrheitsbestätigung

#### Scenario: Reward-Signal widerspricht dem Policy-Gate
- **WHEN** ein hoher erwarteter Reward auf einen Kandidaten mit aktivem Konflikt trifft
- **THEN** bleibt der Kandidat blockiert und der Reward wird nicht als Promotion verwendet

### Requirement: Erklärbare Reward-Berichte

Das System SHALL Reward-Faktoren, ausgeschlossene Faktoren, Anti-Gaming-Prüfungen, Settlement-Status, Wissensversion und verwendete Evidenz in JSON- und CLI-Berichten ausweisen. Berichte SHALL keine Zugangsdaten, privaten Dokumentinhalte oder geheimen Salden offenlegen. Rewards SHALL als Heuristik für Beitrag/Nutzen und nicht als wissenschaftliche Wahrheitswahrscheinlichkeit bezeichnet werden.

#### Scenario: Beitrag wird abgerechnet
- **WHEN** ein Reward auf `settled` wechselt
- **THEN** enthält der Bericht die Faktoren, den Grund, die betroffene Wissensversion und die verwendeten Evidenzreferenzen

#### Scenario: Persönliche Daten im Bericht
- **WHEN** ein Beitrag mit interner Identität und privaten Notizen berichtet wird
- **THEN** werden nur konfigurierte öffentliche/anon­ymisierte Identitätsfelder ausgegeben

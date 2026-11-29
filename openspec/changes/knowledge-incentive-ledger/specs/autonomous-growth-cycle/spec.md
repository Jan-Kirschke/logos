## MODIFIED Requirements

### Requirement: Recherche aus dem aktuellen Wissensstand

Das System SHALL sowohl ausdrücklich vorgegebene Themen als auch begrenzte Rechercheaufträge aus dem aktuellen KG unterstützen. Graphbasierte Auswahl SHALL vorhandene Entitäten und freigegebene Relationen, offene Kandidaten, Konflikte, bisherige Rechercheversuche und ausstehende Incentive-Aufgaben berücksichtigen. Neue akzeptierte Entitäten und Aussagen SHALL im folgenden Lauf neue relevante Recherche ermöglichen. Reward-Signale SHALL nur Rechercheprioritäten beeinflussen und keine Aussagen über Widerlegung, Wahrheit oder Vollständigkeit des gesamten Wissens begründen. Fehlende Kanten und niedrige LNN-Unsicherheit SHALL ebenfalls keine solchen Aussagen begründen.

#### Scenario: Zweiter Lauf verwendet den Wissenszuwachs
- **WHEN** ein erster Lauf eine neue Entität und eine belegte Beziehung veröffentlicht hat
- **THEN** kann der zweite Lauf diese Entität als Ausgangspunkt und die neue Beziehung als gekennzeichneten Extraktionskontext verwenden

#### Scenario: Kein LNN installiert
- **WHEN** ein Wachstumslauf ohne neuronales Modell startet
- **THEN** kann er Rechercheaufträge anhand des KG, offener Kandidaten und zulässiger Incentive-Prioritäten auswählen und vollständig durchführen

#### Scenario: Reward priorisiert eine Evidenzlücke
- **WHEN** eine offene Aufgabe einen erwarteten Wissensnutzen und eine ausstehende, noch nicht abgerechnete Beitragsaufgabe besitzt
- **THEN** darf sie früher recherchiert werden, während Quellen-, Konflikt-, Ontologie- und Promotionsgates unverändert gelten

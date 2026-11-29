## ADDED Requirements

### Requirement: Positiver Open-Access-Live-Gate-Nachweis

Der opt-in Live-Dry-run SHALL mindestens einen zugänglichen Open-Access-Dokumentabruf, eine strikt validierte strukturierte Extraktion, eine exakte Belegzuordnung und einen begrenzten KG-Kontext in einem reproduzierbaren Bericht nachweisen können. Zugängliche und nicht zugängliche Quellen SHALL getrennt ausgewiesen werden. Der Lauf SHALL mutationsfrei bleiben; ein positiver Gate-Nachweis SHALL keine automatische Promotion aktivieren.

#### Scenario: Open-Access-Pilot besteht
- **WHEN** eine freigegebene Open-Access-Fixture abgerufen, korrekt identifiziert, mit KG-Kontext extrahiert und exakt belegt wurde
- **THEN** erhält der Live-Dry-run den Status `complete`, weist Dokument- und Kontextzähler aus und meldet weiterhin null Promotions

#### Scenario: Publisher-Zugriff bleibt eingeschränkt
- **WHEN** einige Quellen 403, 418 oder fehlenden Text liefern, aber mindestens eine Open-Access-Quelle erfolgreich verarbeitet wird
- **THEN** bleiben die Fehler einzeln sichtbar, der Lauf bleibt `blocked` und es wird nichts übernommen

#### Scenario: Wiederholung des positiven Piloten
- **WHEN** derselbe Open-Access-Pilot mit identischen Fixtures und Konfiguration wiederholt wird
- **THEN** bleiben Dokument-IDs, Passagen-Hashes, KG-Kontext und Gate-Entscheidung reproduzierbar und erzeugen keine Kandidaten- oder Promotionsdubletten

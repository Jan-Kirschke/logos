# verified-knowledge-promotion Specification

## Purpose

Diese Fähigkeit kontrolliert den Übergang von vorgeschlagenem zu aktivem Wissen. Sie verhindert ungeprüfte Direktübernahmen, berücksichtigt bestehendes Gegenwissen und erhält Belege, Konflikte und Entscheidungen nachvollziehbar.

## Requirements

### Requirement: Gemeinsamer Übernahmepfad

Alle automatischen Rechercheeingänge SHALL dieselbe Kandidaten-, Prüf- und Veröffentlichungspolitik verwenden. Fragebeantwortung SHALL standardmäßig mutationsfrei sein; ausdrücklich angeforderte Recherche SHALL ebenfalls diesen Pfad verwenden. Produktive Ausführung SHALL keine Entitätsnamen oder Themen als Anlass für synthetische Testbelege erkennen. Eine Übernahmeentscheidung SHALL Kandidaten-ID, zugrunde liegende KG-Version, Prüfgründe und verwendete Belege ausweisen.

#### Scenario: Recherche aus einer Frage
- **WHEN** eine Frage ohne ausdrückliche Recherchefreigabe beantwortet wird
- **THEN** verändert sie weder aktives Wissen noch dessen Quellen und startet keine autonome Recherche

#### Scenario: Legacy-Einstieg zur Recherche
- **WHEN** ein Crawler oder ein investigativer Einstieg neue Aussagen findet
- **THEN** durchlaufen diese dieselben Prüfungen wie ein regulärer Wachstumslauf und schreiben nicht unmittelbar in den aktiven KG

### Requirement: Verifizierte Belege statt erfundener Quellenmetriken

Eine automatische Übernahme SHALL belegte Aussagen aus identifizierten Publikationsversionen voraussetzen. Publikationsidentität, relevante Metadaten und ein behaupteter Peer-Review-Status SHALL durch überprüfbare Quellen außerhalb der LLM-Ausgabe gestützt sein. Unbekannte Metadaten SHALL unbekannt bleiben; fehlende Autoren, Daten, Zitierungen oder Begutachtung SHALL nicht erfunden werden. Negative, nicht passende oder nicht verifizierbare Belege SHALL keine positive Bestätigung auslösen.

#### Scenario: LLM behauptet Peer Review
- **WHEN** allein die Extraktorausgabe eine Publikation als begutachtet bezeichnet
- **THEN** erfüllt diese Publikation die Peer-Review-Freigabebedingung noch nicht

#### Scenario: Widersprechender Suchtreffer und fehlender LLM-Aufruf
- **WHEN** ein Suchtreffer die Behauptung verneint und die Analyse nicht verfügbar ist
- **THEN** wird keine bestätigende Ersatzheuristik ausgeführt und kein Fakt übernommen

### Requirement: Konservative Evidenzschwellen

Eine automatische Faktenübernahme SHALL mindestens zwei ausreichend belegte unabhängige Publikationsursprünge, davon mindestens einen verifiziert begutachteten, voraussetzen. Die bestehenden Standardgrenzen von Quellen-Score 0,75 und kombiniertem Evidenz-Score 0,85 SHALL als konfigurierbare konservative Gates erhalten bleiben. Der Score SHALL als Heuristik und nicht als kalibrierte Wahrheitswahrscheinlichkeit ausgewiesen werden. Kopien, Vorabdruck und spätere Fassung desselben Werks, geteilte Ursprungsdaten sowie ungeklärte Abhängigkeiten SHALL nicht als nachgewiesene unabhängige Replikationen zählen.

#### Scenario: Zwei unabhängige qualifizierte Belege
- **WHEN** zwei überprüfte unabhängige Publikationen eine neue konfliktfreie Aussage stützen und alle weiteren Prüfungen erfolgreich sind
- **THEN** ist die Aussage zur automatischen Übernahme berechtigt

#### Scenario: Vorabdruck und Journalfassung
- **WHEN** dieselbe Untersuchung als Vorabdruck und als Journalartikel gefunden wird
- **THEN** zählt sie als ein Publikationsursprung und erfüllt allein keine Zwei-Quellen-Bedingung

#### Scenario: Gemeinsame Autoren oder ungeklärte Datengrundlage
- **WHEN** die Unabhängigkeit zweier Publikationen nicht ausreichend belegt ist
- **THEN** bleibt der Kandidat außerhalb der automatischen Freigabe und der fehlende Unabhängigkeitsnachweis wird genannt

### Requirement: Konflikte gegen den gesamten relevanten Wissensstand

Vor der Übernahme SHALL das System einen Kandidaten mit aktiven Aussagen und offenen Gegenkandidaten im vergleichbaren Kontext prüfen. Explizite Negation, unvereinbare einwertige Objekte, überlappende Gültigkeit und unbekannte Vergleichbarkeit SHALL berücksichtigt werden. Ein höherer Score allein SHALL bestehendes Gegenwissen nicht stillschweigend ersetzen. Unaufgelöste Konflikte SHALL automatische Übernahme verhindern und beide Seiten mit Belegen sichtbar halten.

#### Scenario: Gegenbeleg zur aktiven Aussage
- **WHEN** ein neuer gut belegter Kandidat einer aktiven Aussage im gleichen Kontext widerspricht
- **THEN** wird er als Konflikt zur Prüfung zurückgestellt, statt ohne Vergleich zum Bestandswissen übernommen zu werden

#### Scenario: Gegenteilige Kandidaten aus getrennten Läufen
- **WHEN** positive und negative Kandidaten zu derselben Aussage in unterschiedlichen Recherchen entstanden sind
- **THEN** werden ihre Evidenzmengen gemeinsam auf Konflikt geprüft, obwohl sie unterschiedliche Kandidaten-IDs haben

#### Scenario: Verschiedene bekannte Zeiträume
- **WHEN** zwei ansonsten gegenteilige Aussagen nachweislich nicht überlappende Gültigkeitszeiträume betreffen
- **THEN** werden sie nicht allein aufgrund ihrer gegensätzlichen Polarität als Widerspruch im selben Zeitraum behandelt

### Requirement: Kontrollierte Entitäts- und Ontologieerweiterung

Neue Entitäten SHALL zusammen mit abhängigen Fakten automatisch übernommen werden können, wenn ihre Identität eindeutig, ihre Typzuordnung belegt und ihre verwendeten Typen und Relationen freigegeben sind. Neue Konzepte, Relationstypen, Regeln oder bisher unbekannte Entitäten ohne automatisch auflösbare Zuordnung SHALL unabhängig vom Evidenz-Score eine explizite Freigabe benötigen und als prüfbare `needs_review`-Kandidaten oder `EntityProposal`-/`OntologyProposal`-Vorschläge im Staging verbleiben. Das System SHALL einen expliziten Review- und Freigabepfad bereitstellen, über den offene Vorschläge inspiziert, in einem `DecisionBatch` mit `ReviewDecision` bestätigt und atomar über den gemeinsamen Publisher einschließlich Index-Rebuild veröffentlicht werden können. Alle Referenzen SHALL vor Veröffentlichung vollständig auflösbar sein.

#### Scenario: Neue Entität mit freigegebenem Typ
- **WHEN** ein qualifizierter Fakt eine eindeutig identifizierte neue Entität mit belegter Zuordnung zu einem vorhandenen Typ benötigt
- **THEN** werden Entität und Fakt gemeinsam validiert und veröffentlicht oder beide bleiben außerhalb des aktiven KG

#### Scenario: Neue Relation ohne Freigabe
- **WHEN** ein Kandidat einen unbekannten Relationstyp benötigt
- **THEN** bleibt er mit der benötigten Ontologieänderung zur Prüfung zurückgestellt und erzeugt keine kaputte aktive Referenz

#### Scenario: Explizite Review-Freigabe eines Entitäts- oder Ontologievorschlags
- **WHEN** ein Prüfer einen gestagten `DecisionBatch` mit neuen Entitäten, Konzepten oder Properties über den Review-Pfad ausdrücklich freigibt
- **THEN** validiert das System sämtliche Querreferenzen, veröffentlicht die Änderungen atomar in die passenden YAML-Zieldateien samt Laufzeitindizes und markiert die einbezogenen Kandidaten als übernommen

### Requirement: Explizite Revision und erneute Prüfung

Eine Ersetzung oder Rücknahme aktiven Wissens SHALL eine nachvollziehbare Prüfentscheidung mit den betroffenen Aussagen und Belegen erfordern. Verifizierte Quellenrückzüge SHALL abhängige Aussagen und Ableitungen erneut prüfbar machen. Das Entfernen der letzten gültigen Unterstützung SHALL nicht automatisch die gegenteilige Aussage beweisen.

#### Scenario: Freigegebene Korrektur
- **WHEN** ein Benutzer nach Sichtung beider Evidenzseiten eine Ersetzung freigibt
- **THEN** wird die neue Entscheidung versioniert veröffentlicht und die bisherige Aussage bleibt historisch zugänglich

#### Scenario: Letzte Unterstützung entfällt
- **WHEN** nach einem verifizierten Quellenrückzug keine gültige Unterstützung mehr besteht
- **THEN** meldet die aktuelle Bewertung fehlende Bestätigung statt aus dem Rückzug eine bestätigte Negation abzuleiten

### Requirement: Wiederholung ohne Mehrfachübernahme

Eine bereits verarbeitete Aussage, Publikationsversion oder Freigabe SHALL bei Wiederholung keine zusätzliche unabhängige Evidenz, zweite Entität oder zweite Promotion erzeugen. Neue Belege SHALL vorhandene Kandidaten ergänzen und eine erneute Prüfung auslösen können. Ein Kandidat SHALL erst nach erfolgreicher Veröffentlichung als übernommen ausgewiesen werden.

#### Scenario: Wiederholung nach Unterbrechung
- **WHEN** ein Lauf nach einer Unterbrechung denselben Kandidaten erneut verarbeitet
- **THEN** erkennt das System eine bereits abgeschlossene Veröffentlichung oder führt die noch fehlende Übernahme genau einmal aus

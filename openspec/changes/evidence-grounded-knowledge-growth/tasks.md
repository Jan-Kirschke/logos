## 1. Unsichere Schreibpfade zuerst stilllegen

- [x] 1.1 Ergänze isolierte Regressionstests für die bestätigende Legacy-Heuristik bei widersprechendem Text, den fehlenden Bestandskonflikt im Wachstumspfad und fehlende Ableitung als falsches Nein; verifiziere, dass die Tests die drei im Review reproduzierten Fehler ohne Netzwerk und ohne Änderungen am Projekt-KG zeigen.
- [x] 1.2 Stelle `ask()` auf ausdrücklich angeforderte Recherche um, entferne produktive Themen-/Namens-Mocks und begrenze Agent/Bootstrapper/Crawler während der Umstellung auf Kandidatenstaging; verifiziere mit Schreibspionen, dass normale Fragen und alle Legacy-Eingänge keine ungeprüften Fakten oder erfundenen Quellen mehr schreiben.

## 2. Kanonische Aussagen und historische Daten

- [x] 2.1 Ergänze in `m3/schema.py` typisierte Aussageobjekte, Polarität, Bedingungen, Relationssignaturen und Ein-/Mehrwertigkeit; verifiziere Bool-, Entitäts- und Messwertfälle sowie ungültige Typen, Einheiten und Relationsreferenzen mit Schematests.
- [x] 2.2 Implementiere stabile Aussage-/Belegidentitäten, externe Q-/P-Zuordnungen und den Vergleichsschlüssel für Gegenkandidaten; verifiziere Aliasnormalisierung, zusätzliche Evidenz ohne Dublette und getrennte Aussagen bei unterschiedlichen Bedingungen.
- [x] 2.3 Normalisiere einzelne und mehrere belegte Entitätstypen im Loader und erweitere die explizite Dateitypliste um kanonische Assertions; verifiziere Legacy-YAML, Domain-Bundles, mehrere Typen und doppelte/ungültige Referenzen ohne Verlust bestehender IDs.
- [x] 2.4 Passe Typ-/Assertion-Leser in Materializern, Embedding-Rendering, Grounder und Walks an die gemeinsame normalisierte Sicht an; verifiziere bestehende Grounding-Fälle und einen mehrtypigen Entitätsfall, ohne neue Grounding-Rangfolgeregeln einzuführen.
- [x] 2.5 Implementiere Gültigkeitsbezug mit `unspecified`, `interval`, `timeless`, Datumspräzision und getrennten Wissensrevisionen; verifiziere Intervallgrenzen, unbekannte Zeit, spätere Erkenntnis über frühere Gültigkeit sowie historische Sichten vor und nach einer Korrektur.
- [x] 2.6 Erhalte referenzierte Quellenversionen, Belegpassagen und Ableitungsprämissen einschließlich Rücknahme-/Ersetzungsbeziehungen; verifiziere, dass eine neue Quellenversion alte historische Antworten nicht verändert und eine Quelle über Wikidata plus Direktfund nicht doppelt zählt.

## 3. Evidenzbasierte Abfragen und ihre Aufrufer

- [x] 3.1 Implementiere direkte strukturierte Abfragen mit Objekt, Bedingungen, `known_at`, `valid_at` und vier Erkenntniszuständen; verifiziere bestätigte, explizit negative, unbekannte, widersprüchliche und nur zeitlich/kontextuell eingeschränkt belegte Fälle.
- [x] 3.2 Passe ASP-Projektion und symbolische Ergebnisauswertung an explizite Polarität und nachvollziehbare Prämissen an; verifiziere, dass ein blockierter Default unbekannt bleibt, Konflikte nicht durch Gewichte verschwinden und uneindeutige Modelle keine willkürliche Bestätigung liefern.
- [x] 3.3 Aktualisiere `m3/tools.py`, MCP-Wrapper, `orchestrator/trace.py` und Pipeline für `truth_status`, nullable `holds`, Herkunft und neue Query-Parameter; verifiziere Serialisierung und End-to-End-Antworten einschließlich der Trennung von `ungrounded` und unbekanntem Wissen.
- [x] 3.4 Passe Dashboard-Daten, Darstellung und gemeinsame Smoke-Fixtures an den neuen Antwortvertrag an; verifiziere, dass unbekannte/widersprüchliche Ergebnisse weder als Nein noch als erfolgreiche Negativfälle erscheinen und unveränderte Grounding-Gold-Ziele erhalten bleiben.

## 4. Gemeinsame Kandidaten- und Freigabepolitik

- [x] 4.1 Verwende das kanonische Aussagemodell in Kandidaten und ergänze lesendes Zusammenführen vorhandener Evidenz samt Gegenkandidaten; verifiziere mehrere Recherchedurchläufe, getrennte positive/negative Kandidaten und dieselbe Entscheidung im Dry-run ohne Persistenz.
- [x] 4.2 Ergänze überprüfbare Quellenmetadaten, Werk-/Versions-Deduplikation und konservative Unabhängigkeitsprüfung vor der Scoreberechnung; verifiziere Zwei-Quellen-/Peer-Review-Gates, Vorabdruck plus Journalfassung, gemeinsame Ursprünge, unbekannte Metadaten und ausschließlich qualifizierte Scorebeiträge bei festem Bewertungszeitpunkt.
- [x] 4.3 Verbinde die Policy mit aktivem Wissen und Gegenkandidaten unter Berücksichtigung von Polarität, Kardinalität, Bedingungen und Zeit; verifiziere Bestandskonflikte, unklare Vergleichbarkeit, getrennte Gültigkeitsintervalle und blockierte automatische Ersetzung trotz höheren Scores.
- [ ] 4.4 Implementiere prüfbare Entscheidungsbatches für neue Entitäten plus Fakten sowie explizite Review-Entscheidungen zu Konflikt, Ersetzung, Rücknahme und Ontologieänderungen; verifiziere abhängige Referenzen, fehlende Freigaben, auditierte Gründe und erneute Prüfung nach Quellenrückzug ohne erfundene Negation.

## 5. Konsistente Veröffentlichung und Bestandsmigration

- [ ] 5.1 Baue zukünftige YAML-Stände und alle drei Laufzeitindizes in einem getrennten Staging-Verzeichnis und berechne einen gemeinsamen Inhaltsfingerabdruck; verifiziere, dass Build-/Validierungsfehler aktive Dateien unverändert lassen und auch Änderungen vorhandener Aussagen die Version ändern.
- [ ] 5.2 Implementiere lokale Schreib-/Lesekoordination, Veröffentlichungsjournal, Backups und Commit-Nachweise; verifiziere mit Fehler-Injektionen vor, während und nach der Veröffentlichung sowie einem zweiten Prozess, dass niemals Teilstände gelesen oder konkurrierende Änderungen überschrieben werden.
- [ ] 5.3 Implementiere Recovery und idempotente Übernahme aus dem Commit-Nachweis, einschließlich unterbrochener Kandidatenstatus-Aktualisierung; verifiziere Neustart, vollständigen Rollback und genau einmal gezählte Promotions nach einem Abbruch.
- [ ] 5.4 Binde Build, Grounder, KG-Tools, LNN-Inferenz, Benchmark und Dashboard an veröffentlichte Versionen und vollständige Cache-/Verbindungsfreigabe; verifiziere sofortige Sichtbarkeit neuen Wissens, Baseline-Konflikte bei manuellen YAML-Änderungen und sicheren Abbruch bei Windows-Dateisperren.
- [ ] 5.5 Ergänze eine mutationsfreie Migrationsvorschau und einen ausdrücklich bestätigten Migrationslauf für Alt-Assertions, Quellen und Kandidaten; verifiziere Mengen-/ID-Abgleich, Quarantäne synthetischer Quellen, Sicherungen, historischen Zugriff und No-op beim zweiten Lauf in einer temporären Projektkopie.

## 6. Wikidata-Startbestand

- [ ] 6.1 Lege ein geprüftes Biologie-Importmanifest mit begrenzten Ausgangsitems, Relations-/Typmappings und eingefrorenen Wikidata-Daten an; verifiziere Herkunft, Revisionen, Prüfsummen, zulässigen Fixture-Umfang und die Trennung von Klasse und Individuum.
- [ ] 6.2 Implementiere die deterministische Importnormalisierung mit externen IDs, Aliasen, Referenzen, Rängen und Qualifiern; verifiziere Namenskollisionen, mehrere Typzuordnungen, zeitliche Angaben, `somevalue`/`novalue` und Zurückstellung nicht unterstützter Bedingungen.
- [ ] 6.3 Ergänze begrenzten opt-in Live-Abruf, standardmäßige Importvorschau und explizite Seed-Freigabe über den gemeinsamen Publisher; verifiziere Offline-Replay, Limits, Bestandskonflikte, Seed-Herkunft ohne erfundenes Peer Review und wiederholten Import ohne neue Datensätze.

## 7. Publikationstext und graphgestützte Extraktion

- [ ] 7.1 Ergänze nach der Scholar-Entdeckung einen begrenzten PMC/JATS-XML-/lokalen Texteingang mit Dokumentidentität, kanonischem Werkbezug, Textart, Abrufzeit und Hash; verifiziere aus Fixtures die korrekte Publikationszuordnung sowie fehlenden Zugriff ohne Snippet-Promotion.
- [ ] 7.2 Sichere externe Dokumentabrufe mit Quellen-/Zielprüfung und Zeit-, Größen- sowie Weiterleitungslimits ab; verifiziere private/lokale Ziele, fremde Weiterleitungen, Zugangsdaten in URLs und übergroße Antworten ohne echte Netzwerkzugriffe.
- [ ] 7.3 Stelle dem Extraktor eine begrenzte, versionsgebundene KG-Nachbarschaft bereit und löse Ausgabeidentitäten mit dem vorhandenen Grounder auf; verifiziere bekannte Aliase, mehrdeutige Namen, neue Entitäten unter bekannten Typen und die Zurückstellung neuer Relationstypen.
- [ ] 7.4 Implementiere exakte Belegstellenprüfung und den budgetierten isolierten Unterstützungstest für Aussage und Passage; verifiziere erfundene Zitate, echte aber unpassende Passagen, Negation, Unsicherheit und verlorene Bedingungen mit kontrollierten Modellantworten.
- [ ] 7.5 Validiere LLM-Ausgaben strikt und entferne jeden bestätigenden Fehlerfallback; verifiziere ungültige Bool-Werte, falsche Dokumentindizes, unaufgelöste Referenzen und Anweisungen im Publikationstext ohne Schreib- oder Policy-Nebenwirkung.

## 8. Geschlossener Wachstumslauf und begrenztes LNN-Signal

- [ ] 8.1 Schließe Suche, Textabruf, KG-Kontext, Kandidatenmerge, Policy und Publisher in `GrowthService` zusammen und leite Agent, Crawler sowie Curiosity dorthin; verifiziere über alle Einstiege dieselben Entscheidungen und das Ende direkter YAML-Schreibpfade.
- [ ] 8.2 Ersetze das auf acht Entitäten begrenzte Curiosity-Scouting durch eine endliche graph-/kandidatenbasierte Rechercheauswahl mit Versuchshistorie; verifiziere nachvollziehbare Prioritäten, keine unnötige Wiederholung und Auswahl neu übernommener Entitäten im folgenden Lauf ohne LNN.
- [ ] 8.3 Ergänze in `growth.yaml`, CLI und Laufbericht die fehlenden Aufruf-/Dokument-/Kontextbudgets, Versionsbezüge und Fehlergründe; verifiziere Grenzen einschließlich fehlgeschlagener Wiederholungen, offene versus begrenzte Domänen und vollständig mutationsfreien Dry-run samt bestehenden Kandidaten.
- [ ] 8.4 Aktualisiere LNN-Samplelabels und Modell-/KG-Versionsprüfung, entferne künstliche Zustimmung nach Promotion und verpflichtendes Retraining pro Fakt; verifiziere Ausschluss unbekannter/konfliktbehafteter Labels sowie funktionsfähige Antworten bei fehlendem, veraltetem oder mangels Klassen nicht trainierbarem Modell.

## 9. Abnahme, Dokumentation und Freigabe

- [ ] 9.1 Ergänze manuell annotierte, zulässig verwendbare Publikationsfixtures und erwartete Entscheidungen für den Biologie-Piloten; verifiziere pro Fall Dokumentidentität, Textbeleg, Metadaten-/Unabhängigkeitsnachweis und Kennzeichnung absichtlich ungültiger Kontrollbelege.
- [ ] 9.2 Führe den vollständigen Offline-Piloten über Seed-Import und zwei Wachstumsläufe aus und erzeuge einen Bericht; verifiziere echten neuen Entitäts-/Beziehungszuwachs, dessen Nutzung im zweiten Lauf, Konfliktzurückstellung, historische Revision, null falsche Promotions in den Kontrollfällen und null Dubletten bei Wiederholung.
- [ ] 9.3 Aktualisiere README, DOCS und CLI-Hilfe zu Migration, expliziter Recherche, Wahrheitsstatus, Zeitabfragen, Seed-Freigabe, Recovery und LNN-Grenzen; verifiziere dokumentierte Offline-Kommandos in einer temporären Projektkopie und kennzeichne Pilot- statt Generalisierungsnachweise.
- [ ] 9.4 Führe die vollständige Offline-Testsuite, relevante Smoke-Tests, beide bestehenden Grounding-Benchmarks und `openspec validate evidence-grounded-knowledge-growth --strict` aus; verifiziere unveränderte Grounding-Gold-Ziele und dokumentiere bewusst korrigierte Closed-World-Erwartungen statt sie als Regression zu kaschieren.
- [ ] 9.5 Erweitere den ausdrücklich aktivierbaren Live-Dry-run-Test auf tatsächlichen Publikationsabruf, Belegzuordnung und KG-Kontext; verifiziere bei freigegebenen API-Zugängen einen mutationsfreien Lauf, dokumentiere sonst den ausstehenden Live-Nachweis und aktiviere unbeaufsichtigte Übernahmen erst nach bestandener Offline-Abnahme und diesem Live-Gate.

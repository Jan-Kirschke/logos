## 1. Fehler- und Gate-Vertrag

- [x] 1.1 Aggregiere Dokumentabruf-, HTTP-, Redirect-, Encoding- und Extraktionsfehler pro Paper im `GrowthReport`; verifiziere, dass ein einzelner Fehler keinen Traceback erzeugt, kein Snippet als Fallback extrahiert wird und der Live-Status `blocked` bleibt.
- [x] 1.2 Ergänze die konfigurierbare öffentliche Provider-Allowlist inklusive `LOGOS_PUBLICATION_HOSTS`; verifiziere Standardhosts, zusätzliche Hosts, Weiterleitungsprüfung und Ablehnung privater Ziele mit Offline-Fake-Sessions.
- [x] 1.3 Ergänze im Live-Report getrennte Zähler für gefundene Papers, erfolgreich geladene Dokumente, übersprungene Dokumente, Extraktionsfehler und Promotions; verifiziere `not_run`, `pending_access`, `complete` und `blocked` ohne aktive KG-Mutation.

## 2. Dokumente und Evidenz

- [x] 2.1 Normalisiere HTML/XML-Dokumente deterministisch in eine gespeicherte sichtbare Textversion und berechne deren Hash; verifiziere stabile IDs, Content-Type-Fallbacks und nicht unterstützte Encodings.
- [x] 2.2 Härtе die Passagenprüfung gegen Whitespace-/Tag-Differenzen, ohne Paraphrasen zu akzeptieren; verifiziere echte Passagen, erfundene Zitate und Passagen aus dem falschen Dokument.
- [x] 2.3 Ergänze kontrollierte Fixtures für mindestens einen zugänglichen Provider, einen 403/418-Fall und eine Weiterleitung; verifiziere Dokumentidentität, Fehlergrund und fehlende Promotion.

## 3. Modell- und Extraktionskompatibilität

- [x] 3.1 Mache das LLM-Modell über `LOGOS_OPENAI_MODEL` sichtbar konfigurierbar und unterstütze GPT-4-/GPT-5-kompatible Token-/Temperaturparameter; verifiziere Request-Form und Modellfehler mit Fake-Clients.
- [x] 3.2 Fordere ein striktes JSON-Schema für Claims und Evidenz an und validiere alle Pflichtfelder, Bool-Werte, Dokumentindizes und Stances; verifiziere ungültige Antworten ohne bestätigenden Fallback.
- [x] 3.3 Begrenze Live-Extraktion auf ein nachvollziehbares Dokument-/Claim-Budget und speichere Modell-, KG- und Laufversion im Bericht; verifiziere Budgetüberschreitung und Wiederholbarkeit.

## 4. Live-Gate-Abnahme

- [x] 4.1 Erweitere den mutationsfreien Live-Dry-run-Test um erfolgreichen Dokumentabruf, KG-Kontext, strukturierte Extraktion und exakte Belegzuordnung; verifiziere Kandidatenablage ohne Promotion oder Indexänderung.
- [x] 4.2 Führe den Offline-Testlauf, die vorhandenen Grounding-Benchmarks und den Live-Dry-run mit freigegebenen Zugangsdaten aus; verifiziere bei Fehlern einen vollständigen `blocked`-Bericht statt Prozessabbruch.
- [x] 4.3 Dokumentiere den bestandenen oder ausstehenden Live-Gate-Nachweis und ändere den Release-Status erst nach bestandener Offline- und Live-Abnahme von Pre-release auf Stable.

## 5. Dokumentation

- [x] 5.1 Aktualisiere README, DOCS und CLI-Hilfe zu Provider-Allowlist, Modellvariable, Fehlerstatus, exakten Zitaten und Live-Gate; verifiziere die dokumentierten Offline-Aufrufe in einer temporären Projektkopie.

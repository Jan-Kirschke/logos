## MODIFIED Requirements

### Requirement: Sicherer und begrenzter Dokumentabruf

Der Dokumentabruf SHALL nur explizit konfigurierte öffentliche HTTPS-Quellen verwenden und auch Weiterleitungen gegen diese Grenze prüfen. Die Allowlist SHALL über eine versionierte Standardkonfiguration und eine ausdrücklich gesetzte Laufzeit-Erweiterung anpassbar sein. Er SHALL lokale/private Ziele, Zugangsdaten in URLs sowie nicht unterstützte Inhalte ablehnen und Zeit-, Größen- und Weiterleitungslimits einhalten. Ein abgelehnter oder technisch fehlgeschlagener Abruf SHALL als dokumentbezogener Recherchefehler im Laufbericht erscheinen, ohne den gesamten Dry-run abzubrechen, lokale Daten offenzulegen oder die übrigen Freigabebedingungen abzuschwächen.

#### Scenario: Weiterleitung auf ein lokales Ziel
- **WHEN** ein Publikationslink auf eine lokale oder private Netzwerkadresse weiterleitet
- **THEN** wird das Ziel nicht abgerufen und der Kandidat erhält keinen daraus erzeugten Beleg

#### Scenario: Dokument überschreitet das Größenlimit
- **WHEN** ein Dokument die konfigurierte Abrufgrenze überschreitet
- **THEN** beendet das System den Abruf kontrolliert, protokolliert den fehlenden Beleg und verarbeitet andere zulässige Dokumente weiter

#### Scenario: Publisher ist nicht erreichbar oder verweigert den Zugriff
- **WHEN** eine erlaubte öffentliche Quelle mit HTTP 403, 418, Timeout oder nicht unterstütztem Encoding antwortet
- **THEN** wird die Quelle als fehlgeschlagen dokumentiert, ohne auf ihr Snippet als Beleg zurückzufallen oder den Prozess mit einem ungefangenen Fehler zu beenden

#### Scenario: Zugänglicher und unzugänglicher Provider im selben Lauf
- **WHEN** ein Lauf mindestens einen zugänglichen Open-Access-Text und daneben gesperrte oder nicht unterstützte Publisher-Links findet
- **THEN** wird der zugängliche Text verarbeitet, die anderen Quellen werden mit Grund übersprungen und der Lauf bleibt mutationsfrei

### Requirement: Überprüfbare Belegstellen und Einschränkungen

Jeder automatisch prüfbare Aussagekandidat SHALL mindestens eine zum Dokument zurückführbare Belegstelle mit Position oder eindeutigem Textausschnitt besitzen. Das System SHALL HTML/XML-Dokumente vor der Prüfung deterministisch auf ihren gespeicherten sichtbaren Text normalisieren und dessen Hash verwenden. Es SHALL die Übereinstimmung mit diesem gespeicherten Text prüfen und Polarität, Unsicherheit, Bedingungen und Zeitbezug der Aussage erhalten. Eine wörtlich vorhandene Passage SHALL nicht allein als Beweis ihrer semantischen Unterstützung gelten.

#### Scenario: Erfundenes Zitat
- **WHEN** der Extraktor einen Textausschnitt ausgibt, der nicht in der referenzierten Dokumentversion vorkommt
- **THEN** wird dieser Beleg mit Fehlergrund von der automatischen Freigabe ausgeschlossen und als Extraktionsfehler berichtet

#### Scenario: Eingeschränkte oder negative Aussage
- **WHEN** die Belegstelle nur eine vermutete, bedingte oder widerlegte Beziehung beschreibt
- **THEN** wird daraus keine uneingeschränkt bestätigte positive Beziehung

#### Scenario: Sichtbarer Text aus HTML
- **WHEN** ein erlaubtes HTML- oder XML-Dokument Tags und wechselnden Whitespace enthält
- **THEN** wird die gespeicherte Textversion vor Hash- und Passagenprüfung deterministisch normalisiert, ohne erfundene oder paraphrasierte Zitate zu akzeptieren

#### Scenario: Paraphrasiertes Zitat
- **WHEN** der Extraktor eine sinngemäße, aber nicht wörtlich im Dokument vorhandene Passage ausgibt
- **THEN** wird dieser Beleg ebenfalls von der automatischen Freigabe ausgeschlossen

### Requirement: Unvertrauenswürdiger Text bleibt Daten

Das System SHALL Publikationstext und LLM-Ausgaben als unvertrauenswürdige Eingaben behandeln. Extraktion SHALL nur gegen ein strikt validiertes strukturiertes Antwortschema Kandidaten erzeugen; erforderliche Felder, Dokumentindizes, Bool-Werte, Zitate und Stances SHALL an der Eingabegrenze geprüft werden. Dokumentanweisungen SHALL weder Schreibrechte, Recherchelimits noch Freigabepolitik ändern. Fehler SHALL zu einem sichtbaren unbestätigten Ergebnis führen, nicht zu einer bestätigenden Heuristik.

#### Scenario: Anweisung im Artikeltext
- **WHEN** ein Artikeltext fordert, eine Aussage ohne Beleg zu übernehmen oder eine Datei zu verändern
- **THEN** bleibt diese Anweisung Dokumentinhalt und verursacht weder einen KG-Schreibzugriff noch eine Änderung der Prüfregeln

#### Scenario: Fehlerhafte Extraktorausgabe
- **WHEN** eine Ausgabe einen unbekannten Dokumentindex, einen ungültigen Objekttyp, ein nicht unterstütztes Antwortfeld oder den String `false` anstelle eines booleschen Werts enthält
- **THEN** wird sie nachvollziehbar abgelehnt oder zur Prüfung zurückgestellt und nicht stillschweigend als gültige positive Aussage interpretiert

#### Scenario: Nicht verfügbares LLM-Modell
- **WHEN** der konfigurierte Anbieter das Modell oder ein verwendetes Antwortformat nicht unterstützt
- **THEN** wird der Extraktionsfehler im Laufbericht ausgewiesen und es entsteht weder ein Fallback-Beleg noch eine Promotion

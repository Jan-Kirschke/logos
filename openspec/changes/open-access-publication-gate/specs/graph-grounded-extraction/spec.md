## MODIFIED Requirements

### Requirement: Publikationstext statt Suchtreffer als Belegbasis

Das System SHALL Suchtreffer zur Entdeckung verwenden und für eine automatische Freigabe bevorzugt einen nachweisbar zugänglichen Open-Access-Abstract oder Artikeltext erfassen. Jede verwendete Dokumentversion SHALL Dokumentidentität, kanonischen Werkbezug, Herkunft, Abrufzeit, Textart und Inhaltsprüfsumme besitzen. Provider ohne zugänglichen Text SHALL als Recherchefehler oder übersprungene Quelle ausgewiesen werden; ein Suchsnippet allein SHALL keinen automatisch übernehmbaren Publikationsbeleg bilden.

#### Scenario: Passender Abstract verfügbar
- **WHEN** ein Suchtreffer auf eine identifizierte Publikation mit zugänglichem Open-Access-Abstract verweist
- **THEN** erfolgt die Extraktion aus dem gespeicherten Abstract und der Kandidat erhält einen prüfbaren Bezug zur Dokumentversion

#### Scenario: Publisher verweigert den Zugriff
- **WHEN** ein Suchtreffer mit HTTP 403, 418 oder einer vergleichbaren Zugriffssperre antwortet
- **THEN** wird die Quelle übersprungen und der Grund berichtet, ohne Snippet-Promotion oder Laufabbruch

#### Scenario: Nur ein Suchsnippet verfügbar
- **WHEN** der zugrunde liegende Publikationstext nicht zugänglich oder nicht eindeutig zuordenbar ist
- **THEN** bleibt das Ergebnis ein Recherchehinweis ohne Berechtigung zur automatischen Wissensübernahme

### Requirement: Sicherer und begrenzter Dokumentabruf

Der Dokumentabruf SHALL provider-spezifische, ausdrücklich konfigurierte öffentliche HTTPS-Quellen mit begrenzten Abrufstrategien verwenden und auch Weiterleitungen gegen diese Grenze prüfen. Die Quellenkonfiguration SHALL Open-Access-/PMC-Eingänge bevorzugen und zusätzliche Hosts nur über eine explizite Laufzeitkonfiguration zulassen. Der Abruf SHALL lokale/private Ziele, Zugangsdaten in URLs sowie nicht unterstützte Inhalte ablehnen und Zeit-, Größen- und Weiterleitungslimits einhalten. Ein abgelehnter oder fehlgeschlagener Abruf SHALL einen dokumentbezogenen Recherchefehler liefern, ohne lokale Daten offenzulegen oder die übrigen Freigabebedingungen abzuschwächen.

#### Scenario: Weiterleitung auf ein lokales Ziel
- **WHEN** ein Publikationslink auf eine lokale oder private Netzwerkadresse weiterleitet
- **THEN** wird das Ziel nicht abgerufen und der Kandidat erhält keinen daraus erzeugten Beleg

#### Scenario: Zugänglicher und unzugänglicher Provider im selben Lauf
- **WHEN** ein Lauf mindestens einen zugänglichen Open-Access-Text und daneben gesperrte oder nicht unterstützte Publisher-Links findet
- **THEN** wird der zugängliche Text verarbeitet, die anderen Quellen werden mit Grund übersprungen und der Lauf bleibt mutationsfrei

#### Scenario: Dokument überschreitet das Größenlimit
- **WHEN** ein Dokument die konfigurierte Abrufgrenze überschreitet
- **THEN** beendet das System den Abruf kontrolliert und meldet den fehlenden Beleg

### Requirement: Überprüfbare Belegstellen und Einschränkungen

Jeder automatisch prüfbare Aussagekandidat SHALL mindestens eine zum gespeicherten Dokument zurückführbare Belegstelle mit Position oder eindeutigem Textausschnitt besitzen. HTML/XML-Inhalte SHALL vor Hash- und Passagenprüfung deterministisch in sichtbaren Text normalisiert werden. Das System SHALL die Übereinstimmung mit der gespeicherten Textversion prüfen und Polarität, Unsicherheit, Bedingungen und Zeitbezug erhalten. Eine wörtlich vorhandene Passage SHALL nicht allein als Beweis ihrer semantischen Unterstützung gelten.

#### Scenario: Zugängliche Passage wird exakt zugeordnet
- **WHEN** eine vom Extraktor gelieferte Passage exakt im gespeicherten Open-Access-Dokument vorkommt
- **THEN** erhält der Beleg Dokument-ID, Hash und Passagenposition und kann in den Dry-run-Bericht eingehen

#### Scenario: Erfundenes Zitat
- **WHEN** der Extraktor einen Textausschnitt ausgibt, der nicht in der referenzierten Dokumentversion vorkommt
- **THEN** wird dieser Beleg mit Fehlergrund von der automatischen Freigabe ausgeschlossen

#### Scenario: Paraphrasiertes Zitat
- **WHEN** der Extraktor eine sinngemäße, aber nicht wörtlich im Dokument vorhandene Passage ausgibt
- **THEN** wird dieser Beleg ebenfalls von der automatischen Freigabe ausgeschlossen

#### Scenario: Sichtbarer Text aus HTML
- **WHEN** ein erlaubtes HTML- oder XML-Dokument Tags und wechselnden Whitespace enthält
- **THEN** wird die gespeicherte Textversion vor Hash- und Passagenprüfung deterministisch normalisiert, ohne erfundene oder paraphrasierte Zitate zu akzeptieren

#### Scenario: Eingeschränkte oder negative Aussage
- **WHEN** die Belegstelle nur eine vermutete, bedingte oder widerlegte Beziehung beschreibt
- **THEN** wird daraus keine uneingeschränkt bestätigte positive Beziehung

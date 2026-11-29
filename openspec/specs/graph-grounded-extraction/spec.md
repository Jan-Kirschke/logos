# graph-grounded-extraction Specification

## Purpose

Diese Fähigkeit erzeugt aus zugänglichen wissenschaftlichen Publikationen belegte Wissenskandidaten und nutzt den vorhandenen Graphen zur Einordnung. Sie trennt Entdeckung, sprachliche Extraktion, Identitätsauflösung und Übernahmeentscheidung.

## Requirements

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

### Requirement: Begrenzter und versionsgebundener Graphkontext

Das System SHALL dem Extraktor relevante bestehende Entitäten, Relationstypen, Typinformationen und akzeptierte Nachbarschaft mit KG-Version und Herkunft bereitstellen. Umfang und Textmenge SHALL begrenzt sein. Kandidaten und unbestätigte Hypothesen SHALL nicht als akzeptierte Kontextfakten erscheinen; abgeleitete Kontextaussagen SHALL als solche kenntlich bleiben und keine unabhängige Evidenz darstellen.

#### Scenario: Bekannte Entität im Paper
- **WHEN** ein Paper einen Alias einer vorhandenen Entität verwendet
- **THEN** enthält der Extraktionskontext deren kanonische Identität, zulässige Relationen und nachvollziehbar ausgewählte Nachbarschaft

#### Scenario: Neuer Graphstand im folgenden Lauf
- **WHEN** ein neuer Wissensstand vollständig veröffentlicht wurde und ein weiterer Extraktionslauf startet
- **THEN** kann dieser Lauf die neuen akzeptierten Aussagen als gekennzeichneten Kontext verwenden und protokolliert die neue KG-Version

### Requirement: Vorhandene Identitäten und echte Neuerungen unterscheiden

Das System SHALL extrahierte Bezeichnungen mit vorhandenen Identitäten abgleichen und typisierte Graphbeziehungen zur Disambiguierung wiederverwenden. Eine fehlende passende Identität SHALL als möglicher neuer Entitätskandidat behandelbar sein. Unsichere Identitäten SHALL nicht gewaltsam an den nächsten Vektortreffer gebunden werden; fehlende Graphkanten SHALL keine Widerlegung der neuen Aussage sein.

#### Scenario: Neue Entität unter vorhandenem Typ
- **WHEN** ein Text eine bisher unbekannte Entität unter einem vorhandenen und belegten Typ beschreibt
- **THEN** erzeugt das System einen Entitätskandidaten mit vorgeschlagener stabiler Identität und abhängigen Aussagekandidaten statt den Lauf wegen der unbekannten Entität abzubrechen

#### Scenario: Mehrdeutiger Name
- **WHEN** mehrere vorhandene Entitäten gleichermaßen zum Namen und Kontext passen
- **THEN** bleibt die Identität zur Prüfung offen und keine abhängige Aussage wird automatisch übernommen

### Requirement: Überprüfbare Belegstellen und Einschränkungen

Jeder automatisch prüfbare Aussagekandidat SHALL mindestens eine zum gespeicherten Dokument zurückführbare Belegstelle mit Position oder eindeutigem Textausschnitt besitzen. HTML/XML-Inhalte SHALL vor Hash- und Passagenprüfung deterministisch in sichtbaren Text normalisiert werden. Das System SHALL die Übereinstimmung mit der gespeicherten Textversion prüfen und Polarität, Unsicherheit, Bedingungen und Zeitbezug erhalten. Eine wörtlich vorhandene Passage SHALL nicht allein als Beweis ihrer semantischen Unterstützung gelten.

#### Scenario: Erfundenes Zitat
- **WHEN** der Extraktor einen Textausschnitt ausgibt, der nicht in der referenzierten Dokumentversion vorkommt
- **THEN** wird dieser Beleg mit Fehlergrund von der automatischen Freigabe ausgeschlossen und als Extraktionsfehler berichtet

#### Scenario: Paraphrasiertes Zitat
- **WHEN** der Extraktor eine sinngemäße, aber nicht wörtlich im Dokument vorhandene Passage ausgibt
- **THEN** wird dieser Beleg ebenfalls von der automatischen Freigabe ausgeschlossen

#### Scenario: Sichtbarer Text aus HTML
- **WHEN** ein erlaubtes HTML- oder XML-Dokument Tags und wechselnden Whitespace enthält
- **THEN** wird die gespeicherte Textversion vor Hash- und Passagenprüfung deterministisch normalisiert, ohne erfundene oder paraphrasierte Zitate zu akzeptieren

#### Scenario: Eingeschränkte oder negative Aussage
- **WHEN** die Belegstelle nur eine vermutete, bedingte oder widerlegte Beziehung beschreibt
- **THEN** wird daraus keine uneingeschränkt bestätigte positive Beziehung

### Requirement: Unvertrauenswürdiger Text bleibt Daten

Das System SHALL Publikationstext und LLM-Ausgaben als unvertrauenswürdige Eingaben behandeln. Extraktion SHALL nur validierte strukturierte Kandidaten erzeugen; Dokumentanweisungen SHALL weder Schreibrechte, Recherchelimits noch Freigabepolitik ändern. Quellenmetadaten, boolesche Werte und Referenzen SHALL an der Eingabegrenze validiert werden. Fehler SHALL zu einem sichtbaren unbestätigten Ergebnis führen, nicht zu einer bestätigenden Heuristik.

#### Scenario: Anweisung im Artikeltext
- **WHEN** ein Artikeltext fordert, eine Aussage ohne Beleg zu übernehmen oder eine Datei zu verändern
- **THEN** bleibt diese Anweisung Dokumentinhalt und verursacht weder einen KG-Schreibzugriff noch eine Änderung der Prüfregeln

#### Scenario: Fehlerhafte Extraktorausgabe
- **WHEN** eine Ausgabe einen unbekannten Dokumentindex, einen ungültigen Objekttyp oder den String `false` anstelle eines booleschen Werts enthält
- **THEN** wird sie nachvollziehbar abgelehnt oder zur Prüfung zurückgestellt und nicht stillschweigend als gültige positive Aussage interpretiert

### Requirement: Extraktion ohne Übernahmerechte

Das System SHALL die Extraktion von der Aktivierung im KG trennen. Ein erfolgreiches Extraktionsergebnis SHALL weder direkt Ontologie- oder Faktendateien ändern noch eine wissenschaftliche Bestätigung behaupten. Vorgeschlagene neue Konzepte, Relationstypen und Regeln SHALL als freigabepflichtige Änderungen markiert werden.

#### Scenario: Sprachlich plausible neue Regel
- **WHEN** der Extraktor eine neue allgemeine Regel vorschlägt
- **THEN** entsteht ein prüfbarer Vorschlag, aber keine neue aktive Schlussregel

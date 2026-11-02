## Context

Motivation und fachlicher Umfang stehen in [proposal.md](proposal.md); die sechs Verträge liegen unter `specs/`.

Beobachteter Ausgangsstand:

- `m3/schema.py` beschreibt vor allem einstellige boolesche Properties. `Entity.instanceOf` ist ein einzelner Typ; Quellen besitzen Datums- und Versionsfelder, aber keine auswertbare Aussagehistorie.
- `m1/grounder.py` kann vorhandene Begriffe anhand typisierter Pfade disambiguieren. Diese Policy und die beiden Grounding-Piloten bleiben erhalten.
- `OpenAIClaimExtractor` erhält Thema und Scholar-Snippets, keinen KG-Kontext. `YamlFactPromoter` benötigt bereits vorhandene Entitäten und prüft neue Relationsreferenzen nicht vor dem Schreiben.
- `GrowthService` übergibt der vorhandenen Policy keinen Bestandskonflikt. Agent, Bootstrapper und Curiosity verwenden daneben direkte Schreibpfade; der Bootstrapper erzeugt sogar synthetische Quellenmetadaten.
- `m3/tools.py` setzt fehlende Ableitung mit `holds=False` gleich. Die ASP-Optimierung kann zwischen positiven und negativen Assertions auswählen und damit einen fachlichen Konflikt verdecken.
- Builds ersetzen die aktuellen Indizes direkt. Mehrere Module halten eigene Caches und Dateiverbindungen; Kuzu-Dateisperren unter Windows sind bereits ein dokumentiertes Problem.
- Das LTC-Modell verarbeitet strukturelle Walks. `lnn/samples.py` erzeugt auch aus nicht anwendbaren Regeln negative Labels; Training und Evaluation sind bislang ein Overfit-Check.
- Die Hauptspezifikationen sind noch leer. Die vorhandenen Changes `graph-constrained-grounding`, `real-data-grounding-benchmark` und `materials-grounding-validation` sind Kontext, keine hier umzuschreibenden Artefakte.

## Goals / Non-Goals

**Goals:**

- Ein lokal betreibbarer, nachvollziehbarer Wachstumsdurchlauf mit kleinem Interface und einer verbindlichen Übernahmeentscheidung.
- Vorhandene Parser, Grounder, YAML-Bundles, Clingo und Indizes weiterverwenden; Änderungen an deren Aufrufern und Tests vollständig durchführen.
- Korrektheit im Fehlerfall und nachvollziehbare Migration vor Menge oder Trainingsgenauigkeit.
- Ein reproduzierbarer Biologie-Pilot über mindestens zwei Läufe, ohne dass Netzwerke oder neuronales Training für dessen Tests erforderlich sind.

**Non-Goals:**

- Kein neues Datenbankprodukt, keine Agentenplattform, kein verteilter Jobdienst und keine allgemeine Event-Sourcing-Infrastruktur.
- Keine vollständige Wikidata-/OWL-Semantik, kein allgemeiner temporaler Theoremprover und keine universelle Interpretation wissenschaftlicher Messintervalle.
- Kein UI-Redesign. Dashboard und MCP werden nur an den neuen Ergebnisvertrag angepasst.
- Keine automatische Revision wissenschaftlicher Regeln und kein zeitliches LNN-Training in diesem Change.

## Decisions

### 1. Ein kanonisches Aussagemodell, getrennte Begriffe

Die folgenden Begriffe werden für diesen Change verbindlich verwendet:

| Begriff | Bedeutung |
| --- | --- |
| Entität | Identifizierbarer Gegenstand des Wissens, unabhängig von seiner Bezeichnung. |
| Relationstyp | Freigegebene Bedeutung einer Beziehung mit zulässigen Argumenttypen und Ein-/Mehrwertigkeit. |
| Aussage | Subjekt, Relation, typisiertes Objekt, Polarität, Bedingungen und Gültigkeitsbezug. |
| Beleg | Nachvollziehbarer Bezug einer Aussage zu einer konkreten externen Quellenversion und Passage. |
| Kandidat | Vorgeschlagene Aussage oder Entität außerhalb des aktiven Wissens. |
| Ableitung | Schluss aus benannten Prämissen und Regeln; kein zusätzlicher externer Beleg. |
| Revision | Zeitlich dokumentierte Änderung der Belege oder Bewertung einer Aussage. |
| Promotion | Erfolgreich veröffentlichte Übernahme eines geprüften Kandidaten. |
| Gültigkeitszeit | Zeitraum, auf den sich eine Aussage über die Welt bezieht. |
| Wissenszeit | Zeitpunkt, ab dem eine Information oder Bewertung in Logos verfügbar war. |

`m3/schema.py` erhält das gemeinsame Modell; der Extraktor pflegt kein konkurrierendes eingeschränktes Bool-Schema mehr. Ein Objekt ist für den Piloten entweder boolesch, eine Entitätsreferenz oder eine Zahl mit Einheits-ID. Bedingungen sind typisierte Schlüssel/Werte mit freigegebenen Bedeutungen. Unbekannte Formen bleiben als Rohvorschlag mit `needs_review` erhalten.

Boolesche Aussagen werden auf eine einheitliche Polaritätsdarstellung normalisiert: das bisherige `lacksProperty(p)` entspricht der negativen Aussage zur booleschen Property `p`, nicht einem zweiten unabhängigen Relationstyp. Vorhandene ASP-Prädikatsnamen erhalten ein geprüftes Mapping; etwaige Brücken werden ausdrücklich deklariert. Insbesondere wird `live_birth` nicht pauschal mit `not lays_eggs` gleichgesetzt.

Properties werden um die benötigte Relationsbeschreibung erweitert, statt daneben eine zweite Ontologie einzuführen. Eine Entität kann mehrere explizit belegte Typzuordnungen besitzen; der bisherige einzelne `instanceOf`-Wert bleibt als Legacy-Eingabe lesbar und wird normalisiert. Loader, Kuzu-Materializer, Grounding-Aufrufer und Walks müssen diese normalisierte Sicht gemeinsam verwenden. Neue allgemeine Grounding-Pfadmuster sind nicht Teil dieses Changes.

**Alternative:** Weitere boolesche Properties für jedes zweite Argument und jede Bedingung würden Identitäten, Maßeinheiten und Kontext verlieren. Ein vollständiges Ontologieframework wäre für den Piloten unnötig.

### 2. Aussageidentität, Belegidentität und Revision auseinanderhalten

Die Aussage-ID entsteht deterministisch aus normalisierten Argumenten, Polarität, Bedingungen und Gültigkeitsbezug. Ein Beleg erhält eine davon unabhängige Identität aus kanonischem Publikationsursprung, Quellenversion und Textstelle. Neue Evidenz erzeugt eine Bewertungsrevision, keine neue gleichbedeutende Aussage.

Gegenkandidaten werden über einen zusätzlichen Vergleichsschlüssel zusammengeführt, der die Polarität nicht enthält. Bei einwertigen Relationen werden unterschiedliche Objekte zusätzlich verglichen. Bei mehrwertigen Relationen sind verschiedene Objekte zunächst kein Widerspruch. Nicht normalisierbare Einheiten, unbekannte Zeitgrenzen oder unklare Kontextgleichheit werden nicht geraten: Der Fall benötigt Prüfung.

YAML bleibt Source of Truth. Neue Aussagen und ihre Revisionslisten liegen unter `assertions/*.yaml` beziehungsweise `datasets/<domain>/assertions.yaml`; der Loader erweitert seine bisher geschlossene Dateitypliste ausdrücklich. Während der Migration sind eingebettete Alt-Assertions lesbar, neue Übernahmen schreiben ausschließlich das kanonische Format. Nach erfolgreicher Migration werden die eingebetteten Kopien entfernt, damit es keine zwei unabhängig änderbaren Wahrheiten gibt.

Quellenversionen und Belegnachweise bleiben adressierbar. Ein aktuelles `Source`-Objekt darf eine ältere referenzierte Version nicht überschreiben. Wiederholte Entscheidungen und Imports besitzen stabile IDs; vollständige Entscheidungsdaten werden vor dem Status `promoted` persistiert.

**Alternative:** Ein Hochzählen des bisherigen `Source.version` ohne ältere Inhalte erhält keine nachprüfbare Historie. Eine neue relationale Hauptdatenbank ist dafür noch nicht erforderlich.

### 3. Zeitsemantik zuerst in Daten und Abfragen

Der Gültigkeitsbezug ist explizit `unspecified`, `interval` oder nachweislich `timeless`. Ein Intervall verwendet `valid_from`/`valid_to` mit dokumentierter halb offener Semantik; eine offene Grenze ist nur dann offen, wenn dies tatsächlich bekannt ist. Jahresangaben behalten ihre Präzision und werden nicht als beobachteter 1. Januar ausgegeben.

Revisionen tragen `recorded_at`, Entscheidung, Belege, Grund und gegebenenfalls `supersedes`/`retracts`. Die Historie enthält auch veröffentlichte Konfliktbewertungen. Aus ihr wird eine Sicht für `known_at` und optional `valid_at` erzeugt. Unbekannte Gültigkeit kann eine nicht zeitbezogene Aussage tragen, aber keine ausdrücklich zeitbezogene Bestätigung.

Publikationsdatum und Quellenalter beeinflussen höchstens die dokumentierte Quellenheuristik. Sie legen weder Sachgültigkeit noch Rücknahme fest. Eine spätere Korrektur ändert die frühere Wissenssicht nicht. Historische Sichten verwenden auch die damals gültigen Quellenbewertungen und die veröffentlichte Ontologie-/Regelversion; bei fehlender passender Version wird keine historische Ableitung behauptet.

**Alternative:** Nur Zeitstempel an Entitäten oder ein Zeitverfall des STS unterscheiden Weltänderung und Erkenntniskorrektur nicht. Ein LNN kann diese fehlende Semantik nicht ersetzen.

### 4. Wikidata als explizit freigegebener Seed

Ein kleines Import-Modul in `m3/` verarbeitet begrenzte Wikidata-Itemdaten und ein versioniertes Mappingmanifest. Eingefrorene Wikidata-JSON-Snapshots sind der Test- und Replay-Eingang; der Live-Abruf derselben Daten ist opt-in, begrenzt und getrennt vom Normalisieren. Es gibt keinen Vollimport und keine unbeschränkte Nachbarschaftssuche.

Das Manifest definiert Ausgangs-QIDs, freigegebene PIDs, lokale Typ-/Relationsmappings, Limits und die referenzierten Quellrevisionen. Externe Identitäten werden als eigene Felder bewahrt; neu benötigte lokale IDs sind deterministisch und ASP-sicher, beispielsweise `wd_q...`. Labels erzeugen keine automatischen Verschmelzungen. `P31`/`P279` werden nur über das geprüfte Typmapping übernommen; eine Art wird nicht allein aufgrund eines Namens zum konkreten Individuum erklärt.

Statement-ID, Rank, Referenzen und Qualifier bleiben im Importnachweis erhalten. Unterstützte Zeitangaben werden normalisiert; `somevalue`, `novalue`, deprecated Statements und unbekannte Bedingungen bleiben unaktivierte Importkandidaten. Die erste ausdrücklich freigegebene Seed-Übernahme ist ein eigener Entscheidungsgrund, keine erfundene Zwei-Paper-Bestätigung. Bestehendes Gegenwissen kann auch diese Freigabe blockieren.

**Alternative:** Ein Live-SPARQL-Ergebnis als unveränderliches Goldwissen wäre schlecht reproduzierbar. Ein eingefrorener, begrenzter Import hält Betrieb und Tests nachvollziehbar.

### 5. Kleiner Publikationsabruf mit überprüfbaren Belegen

`SerperScholarSearch` bleibt der Entdeckungseingang. Danach wird eine Publikation identifiziert und ihr tatsächlich zugänglicher Abstract oder Volltext abgerufen. Für den Biologie-Piloten wird ein begrenzter PMC/JATS-XML-Abruf plus lokal bereitgestellter, mit Herkunft versehener Text unterstützt; andere Formate bleiben Recherchehinweise statt stiller Snippet-Fallbacks. Ein allgemeiner PDF-Parser ist nicht erforderlich.

Jeder Text besitzt Dokument-ID, kanonischen Werkbezug, Herkunfts-URL, Abrufzeit, Textart und Hash. DOI-/Repository-Zuordnungen, Autoren und Statusangaben stammen aus dem Quelldokument oder überprüften Metadaten, nicht aus der LLM-Ausgabe. Ein Repository-Eintrag oder DOI allein beweist kein Peer Review. Dafür wird ein versionierter Nachweis der einschlägigen Veröffentlichungs-/Begutachtungsinformation gespeichert; fehlt er, bleibt der Status unbekannt. Für den Offline-Piloten werden diese Nachweise vorab manuell geprüft.

Textstellen werden gegen den gespeicherten Text geprüft. Zusätzlich erhält ein isolierter Prüfaufruf ausschließlich Aussage und Belegkontext und klassifiziert `supports`, `contradicts` oder `insufficient`; er bekommt keine vermeintliche Bestätigung aus dem KG. Dieses zusätzliche LLM-Signal ist fehlbar und keine unabhängige Publikation. Es kann eine Übernahme blockieren, aber die übrigen Gates nicht ersetzen. Die Prüfung verbraucht das normale LLM-Budget.

Netzwerkzugriffe erlauben nur konfigurierte öffentliche HTTPS-Quellen; Weiterleitungen und Ziele werden erneut geprüft. Lokale/private Ziele, Zugangsdaten in URLs und nicht unterstützte Inhalte werden abgelehnt. Zeit-, Größen- und Weiterleitungslimits schützen den Abruf. Publikationstext wird niemals als Tool-Anweisung ausgeführt. Caches berücksichtigen Nutzungsrechte; Testfixtures enthalten nur zulässig verwendbare Auszüge mit Herkunft.

**Alternative:** Snippets plus vom LLM ausgefüllte Metadaten bestätigen nicht einmal, ob die zitierte Passage existiert. Mehrere LLMs als alleinige Wahrheitsschicht lösen fehlende externe Evidenz ebenfalls nicht.

### 6. Graphkontext nutzen, Neuerungen trotzdem zulassen

Der Wachstumspfad lädt eine festgehaltene KG-Version und sucht bekannte Entitäten anhand von IDs, Aliasen und dem vorhandenen Grounder. Er übergibt eine begrenzte Nachbarschaft mit Typen, freigegebenen Relationsbeschreibungen, Quellenstatus und gegebenenfalls gekennzeichneten Ableitungen an die Extraktion.

Die Extraktorausgabe verweist bevorzugt auf diese IDs, darf aber neue Entitäten unter vorhandenen Typen vorschlagen. Identitätsauflösung und Schemaprüfung erfolgen anschließend unabhängig vom LLM. Kein passender Treffer ist ein möglicher neuer Knoten, kein Beweis gegen die Aussage. Unsichere Verschmelzungen und neue Relationstypen bleiben `needs_review`.

Kandidatenspeicherung und Evidenzzusammenführung werden auch für Dry-run im Speicher wiederverwendet. Dadurch kann eine Vorschau bereits gespeicherte Belege berücksichtigen, ohne `CandidateRepository.save()` aufzurufen. Kandidatenidentität und Gegenkandidatenindex werden gemeinsam migriert.

**Alternative:** Nur exakte bestehende IDs zu erlauben würde den Graphen strukturell am Wachsen hindern. Freie neue IDs ohne Auflösung würden Dubletten erzeugen.

### 7. Eine Freigabeentscheidung für alle Eingänge

`GrowthService` bleibt der koordinierende Einstieg; `PromotionPolicy` bleibt deterministisch. Agent, Crawler und Curiosity liefern ihm Rechercheaufträge beziehungsweise Kandidaten. Der Bootstrapper wird auf reine Kandidatenerzeugung reduziert; synthetische Themen-/Namensabzweige werden in Testfixtures verlagert. `ask()` recherchiert nur bei ausdrücklicher Anforderung.

Die Prüfung erhält den aktuellen KG-Stand, bestehende Gegenkandidaten und überprüfte Evidenz. Es werden nur qualifizierte Belege in die Freigabeentscheidung und ihre Scoreberechnung aufgenommen; sonstige Belege bleiben getrennt sichtbar. Der bisherige kombinierte Score wird als heuristischer Policy-Score bezeichnet, nicht als Wahrscheinlichkeit. Reproduzierbare Bewertung verwendet einen im Lauf festgehaltenen Bewertungszeitpunkt statt mehrfacher impliziter Abfragen der Systemzeit.

Werkidentität, Vorabdruck-/Journalbeziehungen und bekannte gemeinsame Datengrundlagen werden vor dem Zählen zusammengeführt. Unterschiedliche DOI oder leicht verschiedene Titel reichen nicht für Unabhängigkeit. Ungeklärte gemeinsame Autoren/Daten führen konservativ zur Prüfung. Zwei Publikationen sind eine Mindesthürde, kein Wahrheitsbeweis.

Aktives Gegenwissen und qualifizierte Gegenkandidaten verhindern automatische Ersetzung. Der Konflikt wird als eigene versionierte Bewertung veröffentlicht, ohne die Gegenbehauptung als neuen akzeptierten Fakt auszugeben. So können Abfragen einen qualifizierten Widerspruch zeigen, ohne jedem ungeprüften Kandidaten Einfluss auf die Wahrheitssicht zu geben. Ein expliziter Review-Befehl erlaubt begründete Freigabe, Ersetzung oder Rücknahme mit denselben Schema-/Referenzprüfungen; ein hoher Score ersetzt diesen Review nicht.

Neue Entitäten und abhängige Fakten bilden einen Änderungsbatch. Ein ungültiger Typ, eine nicht aufgelöste Referenz oder ein ungeklärter Konflikt verhindert die Aktivierung dieses abhängigen Teils. Freigaben für Ontologieänderungen erfolgen getrennt und niemals als Nebenwirkung einer Faktenpromotion.

**Alternative:** Mehrere unabhängige Schreibpfade würden dieselben Sicherheitsregeln vervielfachen und erneut auseinanderlaufen lassen.

### 8. Vier Erkenntniszustände vor neuronaler Abstimmung

`m3.tools.query`, das MCP-Interface und `Verdict` geben `truth_status` als `confirmed`, `refuted`, `unknown` oder `conflicted` aus. `holds` bleibt zur Übergangsverträglichkeit vorhanden, ist bei den letzten beiden Zuständen aber `None`. Ein separates Parse-/Grounding-Ergebnis hält `ungrounded` von sachlichem Nichtwissen auseinander. Die bisherige `flag`-Abstimmung mit dem LNN ist kein Ersatz für `truth_status`.

Direkte relationale und numerische Aussagen werden mit vollständigen Argumenten und Kontext abgefragt. Strukturierte Queries erhalten optionale Objekt-, Bedingungs-, `known_at`- und `valid_at`-Parameter; bestehende unäre Aufrufe bleiben möglich. Komplexe historische Fragen müssen nicht schon vollständig durch den NL-Parser abgedeckt sein.

Clingo bleibt für das unterstützte Regelfragment zuständig. Positive und negative Evidenz werden getrennt geführt; die bisherige Weight-Optimierung darf den angezeigten Konflikt nicht beseitigen. Negative Unterstützung ist eine explizite Assertion oder eine ausdrücklich negative Schlussregel. `abnormalFor` blockiert nur den Default. Regeln, die von einem konfliktbehafteten Fakt abhängen, liefern daraus keine unqualifizierte Bestätigung. Bei mehreren gleichwertigen symbolischen Modellen wird keine beliebig ausgewählte Modellantwort als eindeutig ausgegeben.

Beliebige qualifizierte Aussagen werden nicht in unäre ASP-Atome gepresst. Wo kein geprüftes Mapping existiert, bleiben direkte Fakten abfragbar, aber weitergehende Ableitungen ausdrücklich nicht unterstützt. Historische beziehungsweise kontextgebundene Sichten können für den kleinen Piloten im Speicher ausgewertet werden; neue persistente Indizes pro historischem Zeitpunkt sind nicht erforderlich.

**Alternative:** Nur einen zusätzlichen Text-Hinweis hinter dem bisherigen Nein auszugeben ließe maschinelle Aufrufer weiterhin falsche Negativlabels konsumieren.

### 9. Veröffentlichung als lokaler, wiederherstellbarer Batch

Es bleibt bei einem lokalen Schreiber. Vor einer Änderung werden Ausgangsversion und geplante Dateiänderungen festgehalten. Der vollständige zukünftige YAML-Stand wird in einem Staging-Verzeichnis validiert; ASP, KuzuDB und LanceDB werden dort gebaut, ohne die aktiven Dateien zu löschen. Ein gemeinsamer Inhaltsfingerabdruck umfasst Aussagen, Revisionen, Quellen und Regeln, nicht nur Knoten-IDs.

Die kurze Veröffentlichungsphase verwendet eine prozessübergreifende lokale Sperre und ein dauerhaftes Journal mit Backups der betroffenen Source-Dateien sowie Referenzen auf alte/neue Indexstände. Alle produktiven Leser und Schreiber koordinieren den Zugriff über dasselbe Modul in `m3/`; während Veröffentlichung oder Recovery ist Warten beziehungsweise `update_in_progress` zulässig. Ununterbrochene Leseverfügbarkeit wird ausdrücklich nicht versprochen.

Erst nachdem Source-Dateien und geprüfte Indizes konsistent installiert sind, wird die neue Version als vollständig veröffentlicht markiert. Der Commit-Nachweis enthält die übernommenen Kandidaten-/Entscheidungs-IDs. Ein Neustart erkennt ein unvollständiges Journal und stellt vor weiterem Zugriff den vorherigen Stand wieder her oder schließt einen nachweislich fertigen Commit ab. Eine nachträglich fehlende Aktualisierung des Kandidatenstatus wird aus dem Commit-Nachweis rekonstruiert. Wiederholungen zählen nicht als neue Promotion.

Caches und offene Verbindungen werden anhand der veröffentlichten Version erneuert; alle Aufrufer einschließlich Grounder, `m3.tools`, LNN-Inferenz, Benchmark und Dashboard benutzen dieselbe Version. Ein erneuter Build und manuelle YAML-Änderungen werden ebenfalls geprüft veröffentlicht. Manuelle Bearbeitung ist außerhalb laufender Veröffentlichungen vorgesehen; vor dem Commit erkannte Abweichungen vom Baseline-Hash führen zum Abbruch. Nicht kooperierende externe Dateischreiber werden durch eine Anwendungssperre nicht zuverlässig kontrolliert. Unaufgelöste externe Kuzu-Dateisperren führen zu einem sicheren Abbruch, nicht zum Löschen aktiver Daten.

**Alternative:** Das heutige atomare Ersetzen einzelner YAML-Dateien genügt nicht für einen Batch mit Quellen, Entitäten und drei Indizes. Eine verteilte Transaktionsinfrastruktur wäre für einen einzelnen lokalen Schreiber unverhältnismäßig.

### 10. Begrenzte Recherchefront statt behaupteter Vollständigkeit

Ein Lauf verarbeitet explizite Themen oder eine deterministisch priorisierte Liste aus offenen Kandidaten, veröffentlichten Konflikten und noch nicht recherchierten passenden Entitäts-/Relationspaaren. Persistiert werden lediglich Grund, letzter Versuch, Wissensversion und Ergebnis, keine neue Jobplattform. Die Auswahl ist domänenbegrenzt und bevorzugt neue beziehungsweise evidenzarme relevante Einträge; sie scannt nicht pauschal jedes Paar und nicht nur die alphabetisch ersten acht Entitäten.

Die bisherigen Grenzen 10/20/5 bleiben. Hinzu kommen explizite Limits für LLM-Aufrufe, Kontextknoten/-text und Dokumentgröße; jeder externe Versuch wird vor dem Aufruf vom Budget abgezogen. Ein CLI-Lauf bleibt endlich. Der zweite Lauf liest den veröffentlichten Zuwachs und kann dessen Nachbarschaft recherchieren. Zeitplanung bleibt bei Task Scheduler oder cron.

Das LNN darf diese Reihenfolge optional ergänzen. Ein aktuelles Modell trägt den KG-/Trainingsversionsbezug; ein veraltetes wird nicht benutzt. Kein verpflichtendes Training nach jeder einzelnen Promotion. `lnn/samples.py` nimmt unbekannte und widersprüchliche Aussagen aus binären Weltwissenslabels heraus; explizit negative Fälle bleiben trainierbar. Fehlende Daten oder Klassen führen zu einem ehrlichen nicht verfügbaren Modell statt künstlichen Negativen. Das Modell erhält in diesem Change keine historische Sequenzarchitektur.

**Alternative:** Modellunsicherheit als einzige Recherchequelle würde ohne Modell nicht funktionieren und niedrige Unsicherheit fälschlich mit vollständigem Wissen verwechseln.

## Risks / Trade-offs

- **Konservative Gates liefern wenig automatische Promotions** → Zunächst erwünscht; Zurückstellungen mit Gründen messen und keine Schwellen nur für eine erfolgreiche Demo senken.
- **Zitate können echt, aber falsch interpretiert sein** → Belegprüfung, isolierte semantische Prüfung, unabhängige Ursprünge und manuell annotierter Pilot; keine Garantie wissenschaftlicher Wahrheit behaupten.
- **Publikationsunabhängigkeit und Peer Review sind nicht immer maschinenprüfbar** → Unbekannt bleibt unbekannt; der Pilot verwendet überprüfte Metadaten, Live-Fälle können Review benötigen.
- **Zeit, Einheit und Kontext sind fachlich komplex** → Nur explizit unterstützte Normalisierung; keine stillen Annahmen oder allgemeine Messwertfusion.
- **Verlust bisheriger scheinbar negativer Antworten** → Bewusste Vertragskorrektur; Fixtures nicht durch erfundene Negativbelege retten, sondern erwartetes `unknown` dokumentieren.
- **YAML und vollständige Indexbuilds skalieren begrenzt** → Kleiner Single-Writer-Pilot mit Batch-Veröffentlichung und Laufzeitmessung; keine Skalierungszusage für Millionen Fakten.
- **Dateisperren oder Prozessabbruch während Veröffentlichung** → Staging, koordinierte Leser, Recovery-Journal und Fehler-Injektionstests, einschließlich Windows.
- **LNN kann nach dem Wachstum vorübergehend fehlen** → Evidenz- und Zeitfunktionen sind unabhängig; Training ist ein getrennt budgetierter Vorgang.
- **Eingefrorene Quellen können lizenzrechtlich eingeschränkt sein** → Nur zulässige Texte/Auszüge verteilen und Herkunft sowie Lizenz im Fixture-Manifest festhalten.

## Migration Plan

1. Vor autonomen Schreibzugriffen zuerst Regressionstests für Legacy-Bestätigung, Bestandskonflikt und `unknown` anlegen; alte direkte Übernahmen deaktivieren und Recherche auf Kandidaten beschränken.
2. Neue Modelle und Legacy-Leseadapter einführen. Eine mutationsfreie Migrationsvorschau erzeugt Zählungen, Zuordnungen, Probleme und eine Prüfsumme des Ausgangsstands.
3. Kuratierte Bestandsdaten als gekennzeichneten Startbestand erhalten, ohne daraus nachträglich Publikationsbelege zu machen. Synthetische Quellen und ausschließlich davon abhängige Aussagen samt Ursprungsinhalt zur Prüfung aussortieren. Bekannte Werte nicht löschen; fehlende Zeit- und Quellenangaben nicht erfinden.
4. Migration erst nach Prüfung des Berichts anwenden. Originaldateien sichern, normalisierte Assertions/Quellversionen erzeugen, Referenzen validieren und den ersten vollständigen neuen Stand über den Batch-Publisher veröffentlichen. Ein zweiter Migrationslauf ist ein No-op.
5. MCP-, Orchestrator-, Dashboard- und Trainingsaufrufer auf den neuen Antwortvertrag umstellen. Smoke- und Benchmarkfälle mit bisherigem Closed-World-Verhalten gezielt neu annotieren; bestehende Grounding-Gold-Ziele unverändert lassen.
6. Wikidata-Pilot und Publikationsfixtures einführen, den Zweilauf-Test mit allen Schutzfällen offline bestehen lassen, anschließend einen ausdrücklich aktivierten mutationsfreien Live-Test durchführen.
7. Autonome Übernahme erst nach diesen Gates aktivieren. Bis dahin bleibt Kandidatenstaging nutzbar. Rücknahme verwendet gesicherte Source-Dateien und den letzten vollständigen Indexstand; bereits entstandene neue Kandidaten und Audit-Nachweise bleiben erhalten. Historie nach dem Formatwechsel wird bei einem Code-Rollback exportiert/gesichert, nicht gelöscht oder von altem Code weitergeschrieben.

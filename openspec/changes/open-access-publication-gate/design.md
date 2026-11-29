## Context

Der vorherige Live-Gate-Change aggregiert Provider- und Modellfehler sicher, bleibt aber bei realen Scholar-Ergebnissen häufig ohne zugänglichen Dokumenttext. Die aktuelle Implementierung unterstützt bereits PMC-/Publisher-Allowlists, sichtbare HTML/XML-Textnormalisierung, exakte Passagenprüfung und mutationsfreie Dry-runs. Der neue Change ergänzt einen reproduzierbaren positiven Open-Access-Pfad, ohne Paywall- oder Bot-Schutz zu umgehen.

## Goals / Non-Goals

**Goals:**

- Open-Access-/PMC-Dokumente bevorzugt und provider-spezifisch abrufen.
- Einen positiven Live-Gate-Pilot mit stabiler Dokument-ID, Text-Hash, exakter Passage und KG-Kontext reproduzierbar machen.
- Fehlerhafte oder gesperrte Quellen neben erfolgreichen Quellen sichtbar verarbeiten.
- Den Release-Status erst nach bestandener positiver Gate-Fixture anheben.

**Non-Goals:**

- Kein Scraping von Paywalls, Login-Flows oder CAPTCHA-/Bot-Schutz.
- Keine automatische Umwandlung von Snippets oder Metadaten in Evidenz.
- Keine Erhöhung der Promotionsrechte des Live-Dry-runs.
- Keine allgemeine Literaturdatenbank oder Providerabstraktion für beliebige Websites.

## Decisions

### 1. Open-Access-first statt Publisher-Retry-Schleife

Die Rechercheauswahl erhält eine bevorzugte Reihenfolge für bekannte Open-Access-/PMC-Eingänge. Publisher-Links bleiben zulässige optionale Quellen, aber 403/418/Paywall-Fehler werden nur berichtet. Es gibt keinen aggressiven Retry, der Schutzmechanismen umgehen könnte.

**Alternative:** Wiederholte Requests mit wechselnden Headern. Das wäre technisch fragil, rechtlich/operativ riskant und widerspricht dem Sicherheitsvertrag.

### 2. Provider-Adapter mit gemeinsamem Dokumentvertrag

Jeder unterstützte Eingang liefert dieselbe `PublicationDocument`-Form: kanonisches Werk, Dokument-ID, Textart, Abrufzeit, URL und Hash. Ein PMC/JATS-Adapter darf XML in sichtbaren Text normalisieren; lokale Fixtures nutzen denselben Vertrag ohne Netzwerk. Providerfehler bleiben im gemeinsamen Berichtsschema.

**Alternative:** Einen universellen Parser für alle Publisher-HTML-Seiten bauen. Das würde Scope und Fehlerfläche unnötig vergrößern.

### 3. Positiver Gate-Pilot über Fixtures und optionalen Live-Lauf

Der Offline-Pilot enthält mindestens eine zulässig verwendbare Open-Access-Fixture, eine gesperrte Quelle und einen absichtlich ungültigen Beleg. Der Live-Lauf muss nur zeigen, dass zugänglicher Text, Belegzuordnung und KG-Kontext zusammen funktionieren; er darf keine Promotion ausführen. Ein fehlender Live-Zugang bleibt ein dokumentierter ausstehender Nachweis.

**Alternative:** Den Release ausschließlich anhand eines zufälligen Scholar-Laufs freigeben. Das wäre nicht reproduzierbar.

### 4. Gate-Report als Release-Grenze

Der Release-Check prüft `status=complete`, mindestens ein zugängliches Dokument, mindestens einen exakt zugeordneten Beleg, nichtleere KG-Kontextmetadaten, null Promotions und keine unerwarteten Mutationen. Gesperrte Quellen allein verhindern den Lauf nicht, aber ein fehlender positiver Open-Access-Nachweis verhindert Stable.

## Risks / Trade-offs

- **Open-Access-Fixtures sind kleiner als reale Literatur** → Als Pilotgrenze dokumentieren und später mehrere Domänen ergänzen.
- **Providerseiten ändern HTML-Strukturen** → PMC/JATS und lokale Fixtures priorisieren; sichtbaren Text hashen und Fehler explizit melden.
- **Ein positiver Pilot kann wissenschaftliche Wahrheit nicht beweisen** → Nur Dokumentzugriff, Identität, Passage und Policy-Gates abnehmen.
- **Mehr Provider erhöhen Pflegeaufwand** → Zunächst wenige explizite Adapter und keine automatische Hostfreigabe.

## Migration Plan

1. Bestehende Fetch-/Evidence-Verträge und Live-Fehleraggregation unverändert beibehalten.
2. Open-Access-/PMC-Fixtures und Adapter ergänzen; Offline-Tests zuerst grün bekommen.
3. Den positiven Gate-Bericht in einer temporären Projektkopie ausführen und Mutationsfreiheit prüfen.
4. Mit freigegebenen Zugangsdaten optional live wiederholen; gesperrte Quellen dokumentieren.
5. Stable-Release erst nach positivem Offline- und Live-Nachweis; bei Fehlschlag bleibt `v0.1.0` Pre-release.

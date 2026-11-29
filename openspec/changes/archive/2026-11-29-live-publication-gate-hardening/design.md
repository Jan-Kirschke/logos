## Context

Die bestehende Offline-Pipeline und der lokale Publication-Publisher sind bereits vorhanden. Der Live-Dry-run in `orchestrator/live_dry_run.py` ruft `GrowthService` auf; dieser verwendet Scholar-Ergebnisse, `fetch_publication`, KG-Kontext und `OpenAIClaimExtractor`. Beobachtet wurden reale Springer-/Publisher-Weiterleitungen, HTTP 403/418, nicht verfügbare Modellnamen, GPT-5-spezifische Request-Parameter und LLM-Zitate, die nicht exakt im gespeicherten Dokument vorkommen.

Die bestehenden Sicherheitsgrenzen sind verbindlich: Nur öffentliche HTTPS-Ziele, keine Zugangsdaten in URLs, begrenzte Antwortgrößen/Weiterleitungen, keine Snippet-Promotion und kein Schreiben im Dry-run.

## Goals / Non-Goals

**Goals:**

- Einen opt-in Live-Dry-run liefern, der reale Provider- und Modellfehler vollständig und maschinenlesbar berichtet.
- Öffentliche Dokumentquellen über eine explizite, erweiterbare Allowlist nutzbar machen.
- HTML/XML-Inhalte deterministisch normalisieren und exakte Belegstellen weiterhin hart prüfen.
- GPT-4-/GPT-5-kompatible strukturierte Extraktionsaufrufe mit konfigurierbarem Modell ermöglichen.
- Erfolgreiche Dokumente trotz einzelner Quellenfehler weiterverarbeiten, aber den Gate-Status bei jedem relevanten Fehler auf `blocked` setzen.

**Non-Goals:**

- Keine automatische Umgehung von Paywalls, Bot-Schutz, 403/418 oder robots-/Nutzungsbeschränkungen.
- Keine Annahme paraphrasierter LLM-Zitate als Beleg.
- Keine automatische Promotion aus dem Live-Dry-run.
- Keine allgemeine Providerplattform oder dynamische Allowlist aus ungeprüften URLs.

## Decisions

### 1. Fehler pro Dokument aggregieren

`GrowthService` fängt Fehler des Dokument-Loaders und der Extraktion an der Laufgrenze ab. Der Fehler erhält Query, Werk-/Dokument-ID und technische Ursache. Das betroffene Paper wird übersprungen; ein Snippet wird nicht als Ersatz an den Extraktor weitergereicht. Andere Papers derselben Recherche dürfen weiterlaufen.

Der Live-Bericht unterscheidet `not_run`, `pending_access`, `complete` und `blocked`. `complete` ist nur zulässig, wenn der aktivierte Lauf keine relevanten Abruf-/Extraktions-/Belegfehler hatte.

**Alternative:** Den gesamten Lauf bei der ersten 403 abbrechen. Das ist für einen Multi-Source-Dry-run unnötig fragil und verhindert diagnostisch verwertbare Teilresultate.

### 2. Explizite, erweiterbare Quellen-Allowlist

Die Standard-Allowlist enthält nur geprüfte öffentliche Provider, die der Offline-/Live-Pilot unterstützt. Zusätzliche Hosts werden ausschließlich über `LOGOS_PUBLICATION_HOSTS` als kommaseparierte Liste ergänzt. Jede Weiterleitung wird erneut validiert; DNS-/IP-Prüfung, HTTPS und Credential-Verbot bleiben unverändert.

**Alternative:** Alle HTTPS-Hosts erlauben. Das würde SSRF- und Datenabflussrisiken an einer Vertrauensgrenze wieder einführen.

### 3. Dokumenttext vor Evidenzprüfung normalisieren

Bei Content-Types mit HTML/XML wird sichtbarer Text mit einem deterministischen Parser extrahiert und Whitespace vereinheitlicht. Genau diese normalisierte Version erhält den Hash und wird an den Extraktor übergeben. `validate_passage` sucht ausschließlich in dieser gespeicherten Version; nicht vorhandene oder paraphrasierte Zitate bleiben ungültig.

**Alternative:** Nur rohe HTML-/XML-Bytes an das LLM senden. Das erschwert exakte Zitate und erzeugt Scheinerfolge durch Tag-/Whitespace-Differenzen.

### 4. Modellkompatibilität über konfigurierbare Request-Form

`LOGOS_OPENAI_MODEL` bestimmt das Modell. GPT-5-Modelle erhalten `max_completion_tokens` und keine nicht unterstützte Sampling-Temperatur; ältere Chat-Modelle behalten die kompatible `max_tokens`-/Temperatur-Form. Das Antwortformat wird über ein striktes JSON-Schema angefordert. Validierungsfehler stoppen nur die Extraktion dieses Laufs und erzeugen keine Kandidaten.

**Alternative:** Ungültige Felder tolerant umbenennen oder fehlende Bool-Werte aus dem Text erraten. Das würde die Evidenzgrenze und die OpenSpec-Anforderung an unvertrauenswürdige LLM-Ausgaben verletzen.

### 5. Tests mit kontrollierten Fehlern

Die Tests verwenden Fake-Sessions und Fake-LLM-Clients für 403/418, Redirects, nicht unterstützte Encodings, Größenlimits, Modellparameter, ungültige JSON-Schemata und nicht vorhandene Passagen. Ein kleiner opt-in Live-Test bleibt separat und mutationsfrei; er darf ohne freigegebene Credentials nur `not_run` oder `pending_access` liefern.

## Risks / Trade-offs

- **Mehr zugelassene Provider vergrößern die Angriffsfläche** → Jeder Host bleibt explizit konfiguriert; Redirects werden erneut geprüft.
- **HTML-Normalisierung kann Dokumentstruktur verlieren** → Der Rohabruf bleibt über URL, Zeit und Hash nachvollziehbar; nur die für Extraktion gespeicherte Textsicht wird verwendet.
- **Viele 403/418 führen weiterhin zu `blocked`** → Das ist ein ehrliches Gate-Signal; unzugängliche Quellen werden nicht als Evidenz ersetzt.
- **Strikte JSON-Schemata können einzelne Modelle ablehnen** → Modellkonfiguration und Fehlerbericht machen den Zustand sichtbar; kein bestätigender Fallback.
- **Live-Ergebnisse ändern sich** → Reports speichern Laufzeit, Dokumentidentität, Hash, Providerfehler und Modellreferenz.

## Migration Plan

1. Bestehende Offline-Fixtures und Regressionstests unverändert grün halten.
2. Allowlist-/Modellkonfiguration und Fehleraggregation hinter den bestehenden Fetch-/Growth-Schnittstellen ergänzen.
3. HTML/XML-Normalisierung und striktes Antwortschema mit Fake-Provider-Tests abnehmen.
4. Live-Dry-run ohne `--enable` und ohne Credentials als mutationsfreien No-op prüfen.
5. Mit freigegebenen Zugangsdaten genau einen Live-Dry-run ausführen; `blocked`-Fehler dokumentieren, nicht automatisch umgehen.
6. Erst nach bestandenem Offline- und Live-Gate kann der Release-Status von Pre-release auf Stable geändert werden.

## 1. Grounding-Vertrag und Kandidaten

- [x] 1.1 Ergänze optionale Graph-Evidenz im Grounding-Ergebnis und verifiziere mit Tests, dass alte GroundedTerm-Daten weiterhin deserialisiert werden.
- [x] 1.2 Erhalte mehrere exakte Lexikon-Treffer statt mehrdeutige Labels zu überschreiben; verifiziere eindeutige Treffer und Kollisionen mit Tests.

## 2. Graphgestützte Rangfolge

- [x] 2.1 Implementiere die begrenzten, typisierten Kompatibilitätspfade über Instanz, Taxonomie und Regel-Antezedens/Konsequenz; verifiziere Richtung und Relationstyp mit KG-Fixtures.
- [x] 2.2 Werte Graphkompatibilität vor LanceDB-Ähnlichkeit aus, ignoriere die abgefragte Property-Assertion als Grounding-Signal und verifiziere eindeutige, fehlende und gleichwertige Evidenz mit Tests.
- [x] 2.3 Erhalte die bisherige Lexikon-/LanceDB-Policy ohne Kontext und verifiziere Mindestkonfidenz sowie ungegroundete Kandidaten bei nicht eindeutiger Kontextlage.

## 3. Parser und Pipeline

- [x] 3.1 Übergib bereits erkannte Terme derselben Aussage als optionalen Kontext an nachfolgende Grounding-Aufrufe; verifiziere Parser-Fälle für Universal-, Instanz- und Property-Aussagen.
- [x] 3.2 Nimm ausgewählte Graph-Evidenz und verbliebene Kandidaten in Pipeline-Trace bzw. IR auf; verifiziere die Diagnose bei Treffer und ungegroundetem Ergebnis.

## 4. Regression

- [x] 4.1 Führe `uv run python -m m1.smoketest`, `uv run python -m m1.smoketest_domains` und `uv run pytest -q` aus; verifiziere, dass bestehende Groundings und symbolische Clingo-Ergebnisse unverändert bleiben.

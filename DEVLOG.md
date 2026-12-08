# Entwicklungsprotokoll – Outreach-Engine

Dieses Protokoll hält fest, was in welchem Schritt gebaut wurde und warum.
Gesamtplan: Recherche-Agent → Schreib-Agent → Prüf-Agent, ein Kern, Use Cases per YAML.

| Schritt | Inhalt | Status |
|---|---|---|
| 1 | Projekt, Datenmodelle, Konfigurationen, API-Anbindung | ✅ fertig |
| 1b | Anbieter-Schalter: Ollama (lokal, kostenlos) oder Claude | ✅ fertig |
| 2 | Recherche-Agent und deterministische Zitat-Prüfung | ✅ fertig |
| 3 | Schreib-Agent | ✅ fertig |
| 4 | Prüf-Agent und Überarbeitungsschleife | ✅ fertig (Qualität durch Modellgröße begrenzt) |
| 5 | Streamlit-Oberfläche | ✅ fertig |
| 6 | Demo-Fälle, README, Zwischenspeicher | ✅ fertig |
| 7 | Überzeugendere Nachricht: Brücken, Gliederung, Recherche pro Quelle, Zahlen-Prüfung | ✅ fertig |

---

## Schritt 1 – Fundament (2026-12-08)

### Was gemacht wurde

1. **Umgebung**
   - Virtuelle Umgebung `.venv` mit Python 3.14 angelegt.
   - Abhängigkeiten installiert und in [requirements.txt](requirements.txt) fest gepinnt:
     `anthropic`, `pydantic`, `PyYAML`, `python-dotenv`, `httpx`, `trafilatura`, `streamlit`.
   - [.env.example](.env.example) als Vorlage für den API-Key, [.gitignore](.gitignore) schließt `.env`, `.venv`, `runs/` und `cache/` aus.

2. **Datenmodelle** – [core/models.py](core/models.py)
   - `Source`: ein abgerufenes Dokument mit Volltext. Gegen diesen Text werden später Zitate geprüft.
   - `FactCandidate` → `Fact`: Aussage + **wörtliches Zitat** + Quelle. `Fact` hat zusätzlich eine ID (`F1` …), die Herkunft (`research` oder `sender`) und `quote_verified`.
   - `Claim`: ein Satz des Entwurfs mit den Fakt-IDs, auf die er sich stützt. Art: `fact_based`, `greeting` oder `call_to_action` (nur die letzten beiden dürfen ohne Beleg sein).
   - `Draft`: Betreff + Liste von Claims + Runde (1 = Erstentwurf, 2+ = Überarbeitung).
   - `Verdict` / `Review`: Bewertung pro Satz – `supported`, `unsupported` oder `generic` (Floskel) – mit Begründung.
   - `RunResult`: der komplette Lauf, wird später als JSON gespeichert und dient als Prüfprotokoll.

3. **Konfiguration statt Code** – [core/config.py](core/config.py), [configs/](configs/)
   - `EngineConfig` beschreibt einen Anwendungsfall vollständig: Eingabefelder, Absender, Empfänger, Ziel, Ton, Wortlimit, Recherche-Schwerpunkte, Verbote, maximale Überarbeitungsrunden.
   - [configs/sales.yaml](configs/sales.yaml): eine Eingabe (Firmen-URL), fiktiver Absender „DataPilot GmbH“ mit drei Produkt-Fakten.
   - [configs/recruiting.yaml](configs/recruiting.yaml): zwei Eingaben (Stellenbeschreibung, Kandidatenprofil), fiktiver Absender „Nordlicht Logistik“.
   - Die Eingabefelder stehen in der YAML-Datei, damit die Oberfläche sie später automatisch erzeugen kann.

4. **API-Anbindung** – [core/llm.py](core/llm.py)
   - Eine einzige Funktion `structured_call(system, user, schema)` für alle Agenten.
   - Nutzt Structured Outputs (`messages.parse` mit Pydantic-Schema): Die Antwort ist garantiert valides JSON im erwarteten Format, kein Parsen von Freitext.
   - Modell per Umgebungsvariable (`OUTREACH_MODEL`, Standard `claude-opus-5-5`), Aufwand per `OUTREACH_EFFORT` (Standard `medium`).
   - Serverseitiger Refusal-Fallback ist aktiviert; Fehler (Auth, Rate-Limit, Verbindung, Ablehnung, abgeschnittene Antwort) werden in eine verständliche `LLMError` übersetzt.

5. **Beispieldaten** – [examples/](examples/)
   - Fiktive Stellenbeschreibung „Senior Data Engineer“ und ein fiktives Kandidatenprofil mit absichtlich passenden Überschneidungen (Kafka, Airflow-Migration, AWS). So hat der Recruiting-Fall in der Demo echte Anknüpfungspunkte.

6. **Setup-Check** – [scripts/check_setup.py](scripts/check_setup.py)
   - Lädt alle Konfigurationen, prüft Beispieldateien, baut die JSON-Schemas und einen Test-Entwurf.
   - Mit `--api` zusätzlich ein echter Mini-Aufruf an die API.

### Ergebnis

```
$ .venv/bin/python scripts/check_setup.py
Konfigurationen:
  ✓ recruiting  2 Eingabefeld(er), 1 Absender-Fakten
  ✓ sales       1 Eingabefeld(er), 3 Absender-Fakten
Modelle:
  ✓ Datenmodelle und JSON-Schemas
Setup OK.
```

Der API-Test (`--api`) ist noch nicht gelaufen, weil noch kein API-Key hinterlegt ist.

### Entscheidungen und Begründung (für das Interview)

- **Absender-Fakten in der Konfiguration:** Eine Sales-Mail muss etwas über das eigene Angebot sagen. Diese Aussagen bekommen IDs (`S1` …) und gelten als belegt. So kann der Prüf-Agent auch strikt bleiben, wenn der Entwurf über den Absender spricht.
- **Gruß und Call-to-Action als eigene Satzart:** Sonst müsste der Prüf-Agent „Viele Grüße“ als unbelegte Aussage ablehnen.
- **Output-Schemas getrennt von Domänenmodellen:** Das Modell liefert nur, was es wissen kann (Aussage, Zitat, Quellen-ID). IDs, URLs und Prüfstatus setzt der Code. So kann das Modell keine Prüfung „vortäuschen“.
- **Fiktive Daten im Recruiting:** Keine echten Personendaten, kein LinkedIn-Scraping.

### Nächster Schritt

Schritt 2: Webseiten abrufen (`httpx` + `trafilatura`, Startseite plus 2–3 Unterseiten), Recherche-Agent, und die deterministische Prüfung, ob jedes Zitat wörtlich im Quelltext steht.

---

## Schritt 1b – Anbieter-Schalter: Ollama oder Claude (2026-12-08)

### Warum
Die Claude API ist kostenpflichtig. Für die Entwicklung soll alles kostenlos und lokal laufen. Ollama war auf dem Rechner (M4 Pro, 48 GB) bereits installiert, mit dem Modell `qwen2.5:14b`.

### Was gemacht wurde
- [core/llm.py](core/llm.py): `structured_call` verzweigt jetzt nach `LLM_PROVIDER`.
  - `ollama` (Standard): Aufruf von `POST /api/chat` mit `format` = JSON-Schema des Pydantic-Modells. Damit erzwingt auch Ollama strukturierte Antworten. Die Antwort wird mit Pydantic validiert.
  - `anthropic`: unverändert (Structured Outputs über `messages.parse`).
- Zwei Ollama-Details, die man kennen muss:
  - `num_ctx` wird explizit auf 32.768 gesetzt. Ohne diese Einstellung kürzt Ollama lange Prompts **stillschweigend** auf ein kleines Standard-Kontextfenster, und die Quellen wären halb abgeschnitten.
  - `$ref`/`$defs` im JSON-Schema werden vor dem Senden aufgelöst (`_inline_refs`), weil verschachtelte Pydantic-Modelle sonst Verweise enthalten, die nicht jedes lokale Backend sauber verarbeitet.
- `temperature: 0` für reproduzierbarere Ergebnisse.
- [.env.example](.env.example) um `LLM_PROVIDER`, `OLLAMA_MODEL`, `OLLAMA_URL` und `OLLAMA_NUM_CTX` erweitert; `.env` angelegt.

### Ergebnis
```
$ .venv/bin/python scripts/check_setup.py --api
  ✓ Modell erreichbar (ollama:qwen2.5:14b): 'OK'
```

### Für das Interview
Der Wechsel des Anbieters ist reine Konfiguration. Kein Agent weiß, welches Modell dahinter steckt. Das ist derselbe Plattformgedanke wie bei den Use-Case-Konfigurationen.

---

## Schritt 2 – Recherche-Agent und Zitat-Prüfung (2026-12-08)

### Was gemacht wurde

1. **Quellen-Adapter** – [sources/](sources/)
   - [sources/web.py](sources/web.py): ruft die Startseite ab (`httpx`), extrahiert den Haupttext (`trafilatura`) und sucht bis zu drei relevante Unterseiten derselben Domain, etwa *über uns*, *presse*, *news*, *karriere* oder *produkte*.
   - Rechtstexte (Impressum, Datenschutz, AGB) und Kontaktseiten werden ausgeschlossen.
   - Pro Seite höchstens 12.000 Zeichen, damit der Prompt auch für lokale Modelle handhabbar bleibt. Wird gekürzt, ist das an `Source.truncated` sichtbar, nicht stillschweigend.
   - [sources/text.py](sources/text.py): eingefügter Text wird direkt zur Quelle (`input:job_description`).
   - [sources/\_\_init\_\_.py](sources/__init__.py): `build_sources(config, inputs)` erzeugt die Quellen anhand der Eingabefelder aus der YAML-Datei. Auch hier gibt es keinen Use-Case-spezifischen Code.

2. **Deterministische Zitat-Prüfung** – [core/quotes.py](core/quotes.py)
   - `quote_in_text(quote, text)` prüft **ohne Sprachmodell**, ob ein Zitat wörtlich im Quelltext steht.
   - Toleriert werden nur typografische Unterschiede: Groß- und Kleinschreibung, Leerzeichen, Anführungszeichen- und Strichvarianten, Markdown-Zeichen. Auslassungen mit „…“ sind erlaubt, wenn alle Teile in der richtigen Reihenfolge vorkommen.
   - Paraphrasen, geänderte Zahlen und zu kurze Zitate werden abgelehnt.
   - 9 Tests in [tests/test_quotes.py](tests/test_quotes.py), alle grün.

3. **Recherche-Agent** – [core/researcher.py](core/researcher.py)
   - Prompt: Fakten mit zeichengenau kopiertem, kurzem Zitat; keine Schlussfolgerungen; konkrete Fakten vor Werbesprache. Die Schwerpunkte kommen aus `fact_focus` der Konfiguration.
   - Danach prüft der Code jedes Zitat. Bestätigte Fakten erhalten die IDs `F1 …`, abgelehnte `X1 …` und bleiben sichtbar.
   - Verwechselt das Modell die Quellen-ID, steht das Zitat aber in einer anderen Quelle, wird die korrekte Quelle zugeordnet.
   - Doppelte Zitate werden entfernt.
   - Absender-Fakten aus der Konfiguration werden als `S1 …` angehängt.

4. **Testskript** – [scripts/run_research.py](scripts/run_research.py)
   ```bash
   .venv/bin/python scripts/run_research.py recruiting --example
   .venv/bin/python scripts/run_research.py sales --url https://www.sipgate.de
   ```

### Ergebnis (mit `qwen2.5:14b`, lokal)

| Fall | Quellen | bestätigte Fakten | abgelehnt | Dauer |
|---|---|---|---|---|
| Recruiting (Beispieldateien) | 2 | 13 + 1 Absender | 0 | 43 s |
| Sales (sipgate.de) | 3–4 Seiten | 8 + 3 Absender | 0 | 41 s |

Beim ersten Sales-Lauf wurde `/impressum` als Unterseite gewählt, weil das Schlüsselwort „press“ im Wort „im**press**um“ steckt. Behoben: Schlüsselwörter müssen jetzt am Anfang eines Pfadsegments stehen, und Rechtstexte sind ausgeschlossen.

### Wichtige Erkenntnis: Zitat belegt ≠ Aussage belegt

Die Zitat-Prüfung beweist nur, dass das **Zitat** echt ist. Sie beweist nicht, dass die **Aussage** des Fakts vom Zitat gedeckt ist. Beispiele aus den Läufen:

- F7 (Recruiting): Aussage „sehr gute Kenntnisse in Python und SQL“. Das Zitat ist nur die Skill-Liste, „sehr gut“ steht da nicht.
- F3 (Sales): Aussage „gilt als Pionier in der VoIP-Technologie“. Das Zitat sagt nur „erster deutscher VoIP-Anbieter für Privatkunden“.

**Konsequenz für die nächsten Schritte:**
- Der Schreib-Agent (Schritt 3) bekommt zu jedem Fakt auch das Zitat zu sehen, nicht nur die Aussage.
- Der Prüf-Agent (Schritt 4) prüft jeden Satz gegen die **Zitate**, nicht gegen die Aussagen des Recherche-Agenten.

So pflanzt sich eine Übertreibung aus der Recherche nicht in die Nachricht fort.

### Entscheidungen und Begründung (für das Interview)

- **Prüfung im Code statt im Modell:** Ob ein Zitat im Text steht, ist eine Suchaufgabe. Dafür braucht es kein Sprachmodell, und das Ergebnis ist 100 % nachvollziehbar.
- **Abgelehnte Fakten bleiben sichtbar:** In der Oberfläche sieht man, was das Modell erfunden hätte. Das schafft Vertrauen.
- **Kein JavaScript-Rendering:** Bewusster Verzicht für den Abend. Seiten, die Inhalte nur per JavaScript laden, liefern wenig Text. Lösung für die Demo: Firma vorher testen und Ergebnisse zwischenspeichern (Schritt 6).

### Nächster Schritt

Schritt 3: Schreib-Agent. Er schreibt den Entwurf nur aus den Fakten und deren Zitaten. Jeder Satz nennt seine Fakt-IDs, und die Vorgaben aus der Konfiguration gelten: Ton, Ziel, Wortlimit, Verbote.

---

## Schritt 3 – Schreib-Agent (2026-12-08)

### Was gemacht wurde

1. **Schreib-Agent** – [core/writer.py](core/writer.py)
   - Bekommt die bestätigten Fakten **mit ihren Zitaten** und die Vorgaben aus der Konfiguration: Absender, Empfänger, Ziel, Ton, Wortlimit, Verbote.
   - Wichtigste Regel im Prompt: Maßgeblich ist das **Zitat**, nicht die Zusammenfassung der Recherche. Das ist die Konsequenz aus der Erkenntnis in Schritt 2.
   - Liefert den Entwurf als Liste von Sätzen (`claims`). Jeder inhaltliche Satz (`fact_based`) nennt alle Fakt-IDs, auf die er sich stützt. Anrede, Grußformel (`greeting`) und Bitte (`call_to_action`) dürfen ohne Beleg sein.
   - Vorgegebener Aufbau: Anrede, 2–4 inhaltliche Sätze, eine konkrete Bitte, Grußformel.
   - `write()` nimmt optional einen vorigen Entwurf und Feedback entgegen. Das ist für die Überarbeitungsschleife in Schritt 4 vorbereitet.

2. **Formale Prüfung ohne KI** – `lint()` in [core/writer.py](core/writer.py)
   - Verweist ein Satz auf Fakt-IDs, die es nicht gibt?
   - Gibt es inhaltliche Sätze ohne Fakt-ID?
   - Ist das Wortlimit überschritten?
   - Fehlt der Call-to-Action?
   - Die Mängel landen in `Draft.lint` und gehen in Schritt 4 direkt in die Überarbeitung, ohne dass das Modell sie erst finden muss.

3. **Testskript** – [scripts/run_draft.py](scripts/run_draft.py) führt Recherche und Schreiben aus und zeigt jeden Satz mit seinen Belegen.
   ```bash
   .venv/bin/python scripts/run_draft.py recruiting --example
   .venv/bin/python scripts/run_draft.py sales --url https://www.sipgate.de
   ```

### Iteration am Prompt

**Erster Lauf (Recruiting):** formal fehlerfrei, inhaltlich schwach.
- „finde deine Erfahrungen … **sehr bemerkenswert**“: eine Bewertung, obwohl der Prompt sie verbietet.
- „erfordert **ähnliche Fähigkeiten** wie du sie hast“: eine Floskel ohne Detail.
- Keine Grußformel, ein Grammatikfehler, ungefragt „Du“.

**Anpassungen:**
- Im Prompt: Konkretheit definiert („Nenne Details aus den Zitaten: Zahlen, Projekte, Technologien“), Aufbau mit Grußformel vorgegeben, Grammatik eingefordert.
- In beiden Konfigurationen: `tone` beginnt jetzt mit „Sie-Form“. Die Anrede ist eine Eigenschaft des Anwendungsfalls, nicht des Kerns.

**Zweiter Lauf:**

| Fall | Wörter | Dauer Schreiben | Formale Prüfung |
|---|---|---|---|
| Recruiting | 76 / 140 | 23 s | keine Mängel |
| Sales (sipgate.de) | 44 / 120 | 19 s | keine Mängel |

Beide Entwürfe haben jetzt den vorgegebenen Aufbau und nennen konkrete Details (Kafka, Airflow, Gehaltsband, Arbeitsmodell). Im Sales-Lauf hat die Zitat-Prüfung aus Schritt 2 erstmals einen erfundenen Fakt abgelehnt.

### Verbleibende Fehler = Testfälle für den Prüf-Agenten (Schritt 4)

Diese Fehler sind formal unauffällig und lassen sich nur inhaltlich erkennen:

| Fall | Satz | Problem |
|---|---|---|
| Sales | „DataPilot **integriert sich gut** in bestehende Systeme wie CRM, ERP und Webshop.“ [S1] | S1 sagt nur, dass DataPilot Daten zusammenführt. „Integriert sich gut“ ist nicht belegt. |
| Sales | „sipgate bietet eine **umfassende** Cloud-Telefonanlage …“ [F1] | Die Wertung „umfassende“ steht nicht im Zitat. |
| Recruiting | „Hallo **Mira**, …“ dann „Sie“ | Uneinheitliche Anrede: Vorname zusammen mit „Sie“. |
| Recruiting | „… – **genau** die Fähigkeiten, die wir … suchen“ [F4, F5, F8, F10] | Leichte Zuspitzung; Grenzfall. |

### Entscheidungen und Begründung (für das Interview)

- **Satzweise Struktur statt Fließtext:** Nur so kann man jeden Satz einzeln belegen, prüfen und in der Oberfläche anklicken.
- **Deterministische Prüfung vor der KI-Prüfung:** Formale Fehler kosten keinen Modellaufruf und sind eindeutig.
- **Kleine lokale Modelle halten sich nicht zuverlässig an „keine Bewertungen“:** Genau deshalb gibt es einen separaten Prüf-Agenten. Der Schreiber soll gut schreiben, der Prüfer soll misstrauisch sein. Beides in einem Prompt funktioniert schlechter.

### Nächster Schritt

Schritt 4:
- Prüf-Agent, der jeden Satz gegen die **Zitate** seiner Fakt-IDs prüft (`supported` / `unsupported` / `generic`).
- Danach die Überarbeitungsschleife (höchstens 2 Runden), in die auch die `lint`-Mängel einfließen.
- Ziel: Die vier Fehler aus der Tabelle oben werden erkannt.

---

## Schritt 4 – Prüf-Agent und Überarbeitungsschleife (2026-12-08)

### Was gemacht wurde

1. **Prüf-Agent** – [core/checker.py](core/checker.py)
   - **Ein Aufruf pro Satz**, nicht pro Nachricht. Ein Prüfer, der die ganze Nachricht sieht, lässt sich leichter vom Gesamteindruck leiten.
   - **Begründung vor Urteil:** Das Schema `ClaimCheckOutput` hat `reasoning` vor `status`. Das Modell muss erst vergleichen und darf dann urteilen.
   - **Vier Urteile:** `supported` (belegt), `unsupported` (unbelegt), `generic` (Floskel), `violation` (Regelverstoß gegen Ton oder Verbote).
   - **Belege mit Herkunft:** Der Prüfer sieht nur die Zitate der genannten Fakten mit ihrer Quelle, zum Beispiel „Zitat aus https://www.sipgate.de“. Die Zusammenfassungen des Recherche-Agenten sieht er nicht, weil sie übertreiben können (Schritt 2).
   - **Zwei Prüfaufträge:**
     - Inhaltliche Sätze werden streng gegen die Zitate geprüft.
     - Anrede, Gruß und Bitte werden nur auf Ton und neue Behauptungen geprüft; Namen sind ausdrücklich erlaubt.
   - **Code vor KI:** Ein inhaltlicher Satz ohne gültige Fakt-ID wird ohne Modellaufruf abgelehnt.

2. **Überarbeitungsschleife** – [core/pipeline.py](core/pipeline.py)
   - Ablauf: Entwurf → Prüfung → Feedback an den Schreiber → neuer Entwurf. Höchstens `max_revision_rounds` (2) Überarbeitungen, also bis zu 3 Entwürfe.
   - Das Feedback enthält pro abgelehntem Satz Urteil und Begründung sowie die formalen Mängel aus `lint`.
   - **Freigegebene Sätze bleiben freigegeben:** Unveränderte Sätze (gleicher Text, gleiche Belege) werden nicht erneut geprüft.
   - **Sicherheitsnetz** (`RunResult.safe_claims()`): Sind nach der letzten Runde noch Sätze abgelehnt, werden sie entfernt. Im Output landet nie eine unbelegte Aussage.
   - Jeder Lauf wird als JSON in `runs/` gespeichert (Prüfprotokoll: Quellen, Fakten, alle Entwürfe, alle Urteile).

3. **Bewertung mit eingebauten Fehlern** – [tests/eval_checker.py](tests/eval_checker.py)
   - 19 Sätze mit bekanntem Soll-Ergebnis, die Fehlerfälle stammen aus echten Entwürfen von Schritt 3.
   - Beispiele: „umfassende Cloud-Telefonanlage“, „50.000 statt 40.000 Unternehmen“, „integriert sich gut“, „Umsatz garantiert um 30 %“, „Hallo Mira“ bei Sie-Form, „sehr gute Kenntnisse“, erfundene Gehaltszahl.

4. **Skript für den kompletten Ablauf** – [scripts/run_pipeline.py](scripts/run_pipeline.py)

### Iterationen

**Bewertung des Prüfers (`tests/eval_checker.py`, qwen2.5:14b):**

| Lauf | Änderung | Treffer | Fehler durchgelassen |
|---|---|---|---|
| 1 | erste Version | 16/18 | **0** |
| 2 | Regel „Namen in der Anrede brauchen keinen Beleg“ | 16/18 | **0** |
| 3 | Herkunft der Zitate im Beleg | 15/18 | **0** |
| 4 | eigener Prüfauftrag für Anrede/Gruß/Bitte; einen falschen Testfall korrigiert | 17/19 | **0** |

In allen Läufen wurde **kein einziger fehlerhafter Satz durchgelassen**. Alle Fehlurteile gingen in die strenge Richtung, betrafen also korrekte Sätze, die abgelehnt wurden.

Lauf 3 hat einen Fehler in meinem eigenen Testfall aufgedeckt: Der Satz „Sie haben *bei FreshCart* 40 Cron-Jobs migriert“ war als belegt markiert, „FreshCart“ steht aber nicht im Zitat. Der Prüfer hatte recht. Der Testfall ist jetzt ein Negativbeispiel.

**Kompletter Ablauf, Recruiting:**

| Lauf | Problem | Behebung |
|---|---|---|
| 1 | Das korrekte Gehaltsband wurde als Verstoß abgelehnt. Die Regel „Gehaltsangaben, die *nicht* in der Stellenbeschreibung stehen“ war für das kleine Modell zu verschachtelt. | Regel eindeutig formuliert: „Erfundene oder veränderte Gehaltszahlen (das Band aus der Stellenbeschreibung darf genannt werden)“. |
| 1 | Der Schreiber hängt Wertungen an („was Ihren Qualifikationen entspricht“), deshalb wurde der persönliche Satz entfernt. | Schreib-Prompt: keine Schlussfolgerungen über Passung, Fakten nebeneinanderstellen, mit Gut-/Schlecht-Beispiel. |
| 2 | Der Schreiber **löschte** die abgelehnte Anrede „Hallo Mira“, statt sie zu korrigieren. | Überarbeitungsanweisung je Urteil: `violation` → umformulieren, `unsupported` → kürzen oder streichen. Zusätzlich prüft `lint` ohne KI, dass Anrede und Grußformel vorhanden sind. |
| 2 | Der Prüfer schwankt: Derselbe Satz wurde in Runde 2 freigegeben und in Runde 3 abgelehnt. | Freigegebene, unveränderte Sätze werden nicht erneut geprüft. |

Ergebnis nach den Korrekturen (218 s, 3 Entwürfe, 1 Satz entfernt):

```
Betreff: Interesse an einem kurzen Telefonat zur Senior Data Engineer Position

Guten Tag Frau Feldmann, ich bin Jana Roth aus dem Recruiting-Team von Nordlicht Logistik.
Sie haben eine Kafka-basierte Streaming-Pipeline aufgebaut und 40 Cron-Jobs nach Apache Airflow migriert.
Wären Sie bereit für ein unverbindliches 15-minütiges Telefonat?
Mit freundlichen Grüßen,
Jana Roth
```

**Kompletter Ablauf, Sales (sipgate.de, 177 s):** Der Prüfer lehnt in allen drei Runden korrekte Sätze ab, etwa „DataPilot bietet eine Plattform, die Daten aus CRM, ERP und Webshop zusammenführt“, obwohl das fast wortgleich mit S1 ist. Nach dem Sicherheitsnetz bleiben nur Anrede, Bitte und Gruß übrig.

### Erkenntnis: Die Grenze ist das Modell, nicht die Architektur

- **Sicherheit (keine unbelegte Aussage im Output)** ist durch Code garantiert: Zitat-Prüfung, formale Prüfung, Sicherheitsnetz. Sie hängt nicht vom Modell ab.
- **Nützlichkeit (wie viel belegter Inhalt übrig bleibt)** hängt von der Urteilsfähigkeit des Prüfers ab. Das 14B-Modell zeigt typische Schwächen kleiner Modelle:
  - Es ist übervorsichtig („‚bietet‘ steht nicht im Beleg“).
  - Begründung und Urteil widersprechen sich manchmal („decken vollständig ab“ → `unsupported`).
  - Es urteilt nicht stabil über Runden hinweg.
- Weiteres Prompt-Tuning bringt hier wenig. Der nächste Hebel ist ein größeres lokales Modell oder Claude, und der Wechsel ist reine Konfiguration (`.env`).

### Entscheidungen und Begründung (für das Interview)

- **Fail-safe statt fail-open:** Im Zweifel wird abgelehnt, und das Sicherheitsnetz entfernt alles Unbelegte. Eine zu kurze Nachricht ist ärgerlich, eine erfundene Aussage in einer Kundenansprache ist ein Reputationsrisiko.
- **Bewertung mit Testfällen statt Bauchgefühl:** Jede Prompt-Änderung wurde mit `eval_checker.py` gemessen. So wurde sichtbar, dass eine Änderung einmal sogar schlechter war (Lauf 3).
- **Die wichtigste Kennzahl ist „Fehler durchgelassen“, nicht „Treffer“.** Bei einem Prüfer ist ein falsches „Ja“ teurer als ein falsches „Nein“.

### Nächster Schritt

- Offen: ein größeres Modell testen, `tests/eval_checker.py` erneut laufen lassen und den Sales-Fall wiederholen.
- Schritt 5: Streamlit-Oberfläche.

---

## Schritt 5 – Streamlit-Oberfläche (2026-12-08)

Entscheidung vorab: Das Modell bleibt vorerst `qwen2.5:14b`. Ein Wechsel ist jederzeit über `.env` möglich.

### Was gemacht wurde

**[app.py](app.py)** – Start mit `.venv/bin/streamlit run app.py`, dann http://localhost:8501 öffnen.

- **Seitenleiste**
  - Auswahl des Anwendungsfalls. Die Liste kommt aus `configs/*.yaml`; eine neue YAML-Datei erscheint automatisch.
  - Anzeige des aktiven Modells.
  - **Gespeicherte Läufe laden:** Läufe aus `runs/` lassen sich ohne Wartezeit anzeigen. Wichtig für die Demo, weil ein Lauf lokal etwa 3–4 Minuten dauert.
  - Kurze Erklärung des Ablaufs.
- **Eingabe:** Die Felder werden aus `config.inputs` erzeugt (`url` → Textzeile, `text` → Textfeld). Beim Recruiting sind die Beispieltexte vorausgefüllt. **Die Oberfläche enthält keinen Use-Case-spezifischen Code.**
- **Fortschritt:** `st.status` zeigt jeden Schritt der Pipeline live an, über den `on_progress`-Callback aus [core/pipeline.py](core/pipeline.py).
- **Ergebnis**
  - Kennzahlen: Quellen, belegte und verworfene Fakten, Anzahl der Entwürfe, Dauer.
  - **Links:** die fertige Nachricht (nur geprüfte Sätze) mit Hinweis, wie viele Sätze entfernt wurden. Bleibt kein inhaltlicher Satz übrig, erscheint ein deutlicher Fehlerhinweis statt einer scheinbar fertigen Nachricht.
  - **Rechts:** jeder Satz zum Aufklappen, mit Urteil (✅ ❌ 💬 ⛔), Begründung des Prüf-Agenten und den Belegen: Fakt, wörtliches Zitat und anklickbarer Quell-Link.
  - **Reiter:**
    - *Verlauf*: alle Entwürfe mit Urteilen, damit man sieht, wie die Überarbeitung gewirkt hat.
    - *Fakten*: belegte und verworfene Fakten. Die verworfenen sind durchgestrichen, mit dem Hinweis, dass die Zitat-Prüfung sie gestoppt hat.
    - *Quellen*: der Volltext jeder abgerufenen Seite.
    - *Protokoll*: vollständiges JSON zum Herunterladen.

**Kleine Erweiterungen im Kern:**
- `RunResult.duration_s` misst die Dauer eines Laufs.
- `list_runs()` und `load_run()` in [core/pipeline.py](core/pipeline.py) listen und laden gespeicherte Läufe.

### Tests

Getestet ohne Browser mit dem eingebauten Test-Framework von Streamlit (`streamlit.testing.v1.AppTest`):

1. Gespeicherte Läufe laden, Recruiting und Sales: keine Fehler. Kennzahlen, Hinweise und Nachricht sind korrekt. Bei Sales erscheint richtig der Hinweis „es bleibt kein inhaltlicher Satz übrig“.
2. Echter Lauf über das Formular (Recruiting): Alle 8 Fortschrittsmeldungen erscheinen. Ergebnis nach 207 s: 3 Entwürfe, die Nachricht entspricht dem Stand aus Schritt 4.

### Entscheidungen und Begründung (für das Interview)

- **Zuerst die Nachricht, darunter die Begründung:** Der Nutzer will die Nachricht. Wer ihr nicht traut, klappt einen Satz auf und sieht Zitat und Quelle. Nachvollziehbarkeit auf Abruf, nicht als Pflichtlektüre.
- **Ehrliche Hinweise:** Entfernte Sätze werden gezählt und angezeigt. Fehlt am Ende jeder Inhalt, gibt es einen Fehler statt eines „fertigen“ Entwurfs aus Anrede und Gruß.
- **Verworfene Fakten sichtbar lassen:** Sie sind der beste Beleg dafür, dass die Zitat-Prüfung etwas tut.
- **Gespeicherte Läufe:** Die Demo hängt nicht von Netz, Website oder Modellgeschwindigkeit ab.

### Nächster Schritt

Schritt 6: Demo-Fälle festlegen und vorab laufen lassen, README mit Architekturskizze, eventuell ein stärkeres Modell für die Demo.

### Nachtrag Schritt 5 – Fortschrittsanzeige pro Schritt

**Wunsch:** Während die Pipeline läuft, soll neben dem Schritt, der gerade ausgeführt wird, ein Ladeindikator stehen.

**Umsetzung** – Klasse `StepTracker` in [app.py](app.py):
- Jede Meldung der Pipeline, die mit „…“ endet, beginnt einen neuen Schritt. Der vorige Schritt wird als erledigt markiert.
- **Laufender Schritt:** drehender Ladekreis (CSS-Animation), fett. Die Kopfzeile der Statusbox zeigt denselben Schritt.
- **Erledigte Schritte:** ✅ plus Dauer in Sekunden, z. B. „Recherche-Agent liest 2 Quelle(n) 43 s“. So sieht man nebenbei, welcher Agent wie lange braucht.
- **Ergebnisse** ohne „…“, z. B. „Entwurf 2 freigegeben.“: eingerückt mit ↳.
- **Bei einem Fehler** wird der laufende Schritt mit ❌ markiert.
- Gilt für alle Anwendungsfälle; die Oberfläche bleibt use-case-neutral.

**Test:** Ein Ersatz für die Pipeline sendet die echten Meldungen. Nach jeder Meldung wurde der angezeigte Stand geprüft: Immer genau ein Schritt hat den Ladekreis, alle vorherigen sind erledigt, am Ende läuft keiner mehr.

---

## Schritt 6 – Demo-Vorbereitung, Cache, README (2026-12-08)

### Was gemacht wurde

1. **Website-Cache** – [sources/web.py](sources/web.py)
   - Jeder Abruf wird in `cache/web/<hash>.json` gespeichert und standardmäßig wiederverwendet.
   - Die Demo läuft dadurch ohne Netz und mit identischen Quellen: live 0,66 s, aus dem Cache 0,014 s, Inhalt identisch.
   - In der Oberfläche gibt es bei URL-Eingaben die Checkbox „Website neu abrufen“. `run()` und `build_sources()` haben dafür den Parameter `use_cache`.

2. **Kuratierte Demo-Läufe** – [demo/](demo/)
   - `runs/` ist nicht eingecheckt (Arbeitsprotokolle), `demo/` schon. In der Oberfläche stehen Demo-Läufe mit ⭐ oben.
   - Auswahl per Skript nach (inhaltliche Sätze, wenig entfernt, verworfene Fakten):

   | Demo | Quelle | Zeigt |
   |---|---|---|
   | `01_recruiting_belegte-Direktansprache` | Beispieldateien | Normalfall: konkrete, belegte Ansprache; Überarbeitung korrigiert „Hallo Mira“ und Zuspitzungen |
   | `02_sales_Ueberarbeitung-wirkt` | adstark.de (Lauf aus der Oberfläche) | „genau die richtigen Bewerber“ wird abgelehnt, Entwurf 2 ist freigegeben |
   | `03_sales_Sicherheitsnetz-greift` | sipgate.de | verworfener Fakt (Zitat erfunden); Sicherheitsnetz entfernt alles Unbelegte |

   - Ein zusätzlicher Sales-Lauf mit sipgate.de bestätigte: Mit qwen2.5:14b lehnt der Prüfer dort reproduzierbar alle inhaltlichen Sätze ab.

3. **Formale Prüfung erweitert** – `lint()` in [core/writer.py](core/writer.py): Die Grußformel muss den Namen des Absenders enthalten. Anlass: Im adstark-Lauf endete der freigegebene Entwurf mit „Mit freundlichen Grüßen,“ ohne Namen.

4. **[README.md](README.md) neu geschrieben**, für alle, die sich das Repo ansehen:
   - Problem, Ablauf als Mermaid-Diagramm, Tabelle aller Stufen (KI oder Code).
   - Das Prinzip „Die KI schlägt vor, der Code garantiert“.
   - YAML-Auszug, Schnellstart, Ergebnisse und Grenzen.

5. **[DEMO.md](DEMO.md)**, ein Leitfaden für das Interview:
   - Vorbereitung und Ablauf in 5 Akten (ca. 5–7 min).
   - Kernaussagen, wahrscheinliche Fragen mit Antworten und ein Notfallplan.
   - Enthält eine fertige YAML-Datei `speaker.yaml` für die Live-Demo „neuer Anwendungsfall ohne neuen Code“.

### Tests

- Cache: Ein Live-Abruf und ein Cache-Abruf liefern identische Texte; die IDs werden korrekt neu nummeriert.
- `speaker.yaml` aus DEMO.md wurde testweise nach `configs/` kopiert. Ergebnis: Sie erscheint als dritter Anwendungsfall mit den Feldern „Event-Beschreibung“ und „Profil der Person (fiktiv)“, ohne Codeänderung. Danach wurde sie wieder entfernt, damit sie im Interview live angelegt werden kann.
- Alle drei Demo-Läufe laden fehlerfrei mit dem erwarteten Hinweis (Sicherheitsnetz / alle belegt / kein Inhalt).
- Neue `lint`-Regel: Grußformel ohne Namen wird bemängelt, mit Namen nicht.

### Bekannte Schwächen (ehrlich benannt)

- **Perspektivfehler:** Im adstark-Lauf schrieb der Schreib-Agent in Entwurf 1 „Mit *unserem* … Verfahren“ über das Angebot der Zielfirma, als wäre es DataPilots. Der Prüfer hat den Satz freigegeben, weil die Zahlen stimmten. Möglicher nächster Schritt: Der Prüfer bekommt die Regel „wir/unser = Absender“ und Testfälle dafür.
- **Inhaltliche Relevanz:** Der adstark-Entwurf ist belegt, verbindet die Fakten aber nicht mit dem Angebot des Absenders. Das ist korrekt, aber als Verkaufsnachricht schwach. Ob ein größeres Modell das besser macht, ist noch nicht gemessen.
- **Sales mit dem 14B-Modell** ist oft zu streng (siehe Schritt 4).

### Stand

Alle 6 Schritte des Plans sind umgesetzt. Mögliche Erweiterungen:
- Größeres Modell messen: `tests/eval_checker.py`, Sales-Fall, Laufzeit.
- Testfälle für Perspektivfehler ergänzen.
- Git-Repository anlegen und veröffentlichen.

---

## Schritt 7 – Überzeugendere Recruiting-Nachricht: Brücken statt Behauptungen (2026-12-08)

### Ausgangslage

Feedback: Der Recruiting-Text ist korrekt, aber nicht überzeugend. Er sagt nichts über das Unternehmen, und es fehlt, warum die Person passen könnte.

```
Guten Tag Frau Feldmann, ich bin Jana Roth aus dem Recruiting-Team von Nordlicht Logistik.
Sie haben eine Kafka-basierte Streaming-Pipeline aufgebaut und 40 Cron-Jobs nach Apache Airflow migriert.
Wären Sie bereit für ein unverbindliches 15-minütiges Telefonat?
```

**Ursache:** Die Regel „keine Schlussfolgerungen über Passung“ aus Schritt 4 hat Floskeln verhindert, aber auch jede Begründung, warum die Person passt.

### Lösung: Passung zeigen, nicht behaupten

1. **Neue Satzart `match` („Brücke“)** – [core/models.py](core/models.py)
   - Eine Brücke verbindet einen Fakt aus einer Quelle mit einem Fakt aus einer anderen Quelle, die dieselbe Sache betreffen. Beispiel: Profil „40 Cron-Jobs nach Airflow migriert“ und Stelle „Du migrierst Batch-Jobs von Cron auf Airflow“.
   - Sachliche Verbindungen („genau diese Migration steht bei uns an“) sind erlaubt, Pauschalurteile („passt perfekt“) bleiben verboten.

2. **Gliederung pro Anwendungsfall** – `structure` in der YAML-Datei ([configs/recruiting.yaml](configs/recruiting.yaml))
   - Recruiting: Anrede → Unternehmen und Team → Aufgabe → zwei Brücken → Rahmenbedingungen → Bitte → Gruß.
   - Sales: Anrede → Bezug zur Firma → eine Brücke (Zielfirma ↔ Angebot des Absenders) → Bitte → Gruß.
   - Der Kern bleibt use-case-neutral.

3. **Schreib-Agent** sieht die Fakten jetzt **nach Quelle gruppiert** (Stellenbeschreibung / Kandidatenprofil / Absender), damit er weiß, welche Seite welcher Fakt ist.

4. **Prüf-Agent**
   - Code: Eine Brücke muss Belege aus **zwei verschiedenen Quellen** zitieren.
   - KI: eigener, enger Prüfauftrag für Brücken mit vier Fragen (linke Seite belegt? rechte Seite belegt? gemeinsames Wort in beiden Zitaten? Pauschalurteil?) und Beispielen.

5. **Recherche pro Quelle** – [core/researcher.py](core/researcher.py): ein Aufruf je Quelle statt einer für alle. `min_facts`/`max_facts` gelten jetzt je Quelle.

6. **Zitat-Prüfung**: Doppelpunkt und Semikolon gelten als Typografie. Aus „## Skills\nPython …“ macht das Modell oft „Skills: Python …“; das wurde bisher fälschlich verworfen.

7. **Neue Prüfung ohne KI: Zahlen** – `numbers_in()` in [core/checker.py](core/checker.py): Jede Zahl in einem inhaltlichen Satz oder einer Brücke muss in den zitierten Belegen stehen („40.000“ = „40000“). Erfundene Gehälter oder veränderte Zahlen fallen ohne Modell auf. 8 Tests in [tests/test_code_checks.py](tests/test_code_checks.py).

### Iterationen und Fehler, die dabei aufgefallen sind

| Lauf | Beobachtung | Ursache | Reaktion |
|---|---|---|---|
| Test 1 | Alle schlechten Brücken abgelehnt, aber **auch alle guten** („genau diese Migration“ als Pauschalurteil gewertet) | Allgemeine Regel zu unscharf für 14B | Eigener Prüfauftrag mit vier Fragen und Beispielen → 25/27 |
| Pipeline 1 | Brücke „genau diese Migration steht bei uns an“ zitiert als Stellen-Seite den **Telematik**-Fakt | Der Schreiber hat das **Beispiel aus meinem Prompt kopiert**; einen passenden Stellen-Fakt gab es nicht | Siehe nächste Zeile |
| Pipeline 1 | Recherche lieferte nur 9 Fakten; Airflow-Aufgabe, Gehaltsband und Arbeitsmodell fehlten | Ein Aufruf über alle Quellen mit langer Schwerpunkt-Liste | Recherche pro Quelle → 16 Fakten |
| Selbstkritik | Die Prompt-Beispiele stammten aus dem Demo-Fall (Cron/Airflow, Kafka, „Hallo Mira“) – **und dieselben Sätze stehen im Fehlertest** | Datenleck zwischen Prompt und Test schönt die Messung | Alle Beispiele aus einer anderen Branche (Einzelhandel/Kassensystem, SAP), andere Namen. Ergebnis danach: 26/27, also ehrlich gemessen ähnlich gut |
| Pipeline 2 | Kafka-Brücke mit zwei *Profil*-Fakten und der Behauptung „nutzen wir auch“ | Schreiber | **Von der Prüfung im Code abgelehnt** (Brücke ohne zweite Quelle) – ohne Modellaufruf |
| Pipeline 2 | Brücke „Prognosemodell ↔ ETL-Strecken *bei FreshCart*“ **wurde freigegeben** | Prüfer zu großzügig: verschiedene Tätigkeiten, falsche Firma | Im finalen Text nicht enthalten (vom Schreiber gestrichen). Als Testfall aufgenommen, Prüfauftrag verschärft: Gemeinsamkeit muss in **beiden** Zitaten vorkommen, Firmen/Orte müssen im Zitat stehen |
| Test 2 | Prognose/ETL wird jetzt erkannt; „bei FreshCart“ rutscht weiter durch; zwei gute Brücken werden wieder zu streng bewertet: 25/29 | Grenze des 14B-Modells: Jede Verschärfung macht es an anderer Stelle übervorsichtig | Prompt-Tuning beendet; stattdessen die Zahlen-Prüfung im Code |

### Ergebnis

**Recruiting** (241 s, 16 Fakten, Entwurf 2 vollständig freigegeben):

```
Betreff: Interesse an einem Telefonat zur Stelle Senior Data Engineer bei Nordlicht Logistik

Guten Tag Frau Feldmann, ich bin Jana Roth aus dem Recruiting-Team von Nordlicht Logistik.
Nordlicht Logistik organisiert Lkw-Transporte für über 400 mittelständische Händler in Norddeutschland. Unser Data-Team besteht aktuell aus fünf Personen.
Als Senior Data Engineer entwickeln Sie Datenpipelines für Telematikdaten aus rund 1.200 Fahrzeugen in Echtzeit und migrieren bestehende Batch-Jobs von Cron-Skripten auf Apache Airflow.
Sie haben bei FreshCart Online GmbH 40 Cron-Jobs nach Apache Airflow migriert – genau diese Migration steht auch bei uns an.
Die Stelle ist hybrid (2 Tage pro Woche im Büro) und der Gehaltsband beträgt 75.000 – 90.000 € brutto jährlich.
Wären Sie bereit, ein unverbindliches Telefonat zu einem späteren Zeitpunkt einzugehen?
Vielen Dank und beste Grüße,
Jana Roth
```

Gegenüber vorher: Unternehmen, Team, Aufgabe und Rahmenbedingungen sind drin, und die Brücke zeigt konkret, warum die Person passt. Als neuer Demo-Lauf `demo/01_recruiting_belegte-Direktansprache.json` gespeichert.

**Sales (sipgate.de, 190 s):** erstmals freigegeben mit Inhalt statt leer nach dem Sicherheitsnetz, inklusive einer Brücke (CRM-Anbindung ↔ Daten zusammenführen). Schwächen: Die Anrede fehlt am Anfang, „Guten Tag“ steht in der Grußformel, und „integriert“ ist stärker als S1 („führt zusammen“). Deshalb nicht als Demo übernommen.

### Bekannte Schwächen

- „bei FreshCart Online GmbH“ steht nicht im zitierten Fakt (inhaltlich laut Profil korrekt, aber nicht durch das Zitat belegt). Der Prüfer lässt das durch; der Testfall dafür ist rot.
- Sprachliche Fehler des 14B-Modells: „*der* Gehaltsband“, „ein Telefonat … einzugehen“.
- Nur eine statt zwei Brücken: Die zweite (Kafka) war unbelegt und wurde zu Recht entfernt.

### Für das Interview

- **„Passung zeigen statt behaupten“:** Eine Brücke ist eine überprüfbare Behauptung (zwei Zitate, ein gemeinsames Wort). „Passt perfekt“ ist es nicht.
- **Datenleck zwischen Prompt und Test selbst gefunden:** Beispiele im Prompt dürfen nicht aus den Testfällen stammen, sonst misst man Auswendiglernen.
- **Was ein kleines Modell nicht zuverlässig kann, übernimmt der Code:** Quellenanzahl einer Brücke, Zahlen, Zitate. Die Prüfungen im Code wachsen mit jedem gefundenen Fehlertyp.

## Schritt 8 – Mehrere Recruiting-Beispiele und allgemeiner Absender (2026-12-08)

### Was gemacht wurde

- **Beispiel-Sets in der Konfiguration:** Neues Modell `ExampleSet` (`core/config.py`) mit Name, Label und Werten je Eingabefeld. Ein Wert ist entweder Text oder ein Pfad unter `examples/`. `EngineConfig.example(name)` liefert ein Set, ohne Namen das erste. Das alte Feld `example_file` am Eingabefeld ist entfallen.
- **Vier Recruiting-Paare** unter `examples/recruiting/` (Stelle + fiktives Profil):
  - `data-engineer` (bisheriges Beispiel, per `git mv` verschoben)
  - `frontend` – Bank, AngularJS→React, Storybook, Barrierefreiheit
  - `kundenservice` – Stadtwerke, Teamleitung, Ticketsystem, Bearbeitungszeit
  - `schwache-passung` – Backend-Stelle (Java/Kubernetes) gegen ein Data-Analyst-Profil. Zeigt, dass die Engine keine Passung erfindet, wo keine belegbar ist.
- **Absender allgemein:** Statt fest „Nordlicht Logistik“ schreibt jetzt „Jana Roth, Talent Acquisition“ für „das Unternehmen aus der Stellenbeschreibung“. Sonst hätte der Absender bei den neuen Beispielen nicht gepasst.
- **Oberfläche:** Auswahl des Beispiels per Dropdown über dem Formular („– eigene Eingabe –“ oder ein Set). Die Feld-Keys enthalten den Beispielnamen, damit beim Wechsel die Texte neu geladen werden.
- **Skripte:** `--example [NAME]` in `run_research.py`, `run_draft.py`, `run_pipeline.py`. `check_setup.py` prüft, dass jedes Set alle Felder füllt und die Dateien existieren.
- README und DEMO.md (Speaker-Beispiel im neuen Format) angepasst.

### Stand

`check_setup.py` und die App laden alle vier Sets. Ganze Pipeline-Läufe für die neuen Beispiele stehen noch aus (der Testlauf wurde abgebrochen). Die Auswertung und mögliche Demo-Läufe folgen.

## Schritt 9 – Profil-Einstellungen in der Oberfläche (2026-12-08)

### Was gemacht wurde

- **Bereich „👤 Profil“** über dem Eingabeformular, je Anwendungsfall: Name, Rolle, Unternehmen, Absender-Fakten (einer pro Zeile), Empfänger, Ziel, Ton, Sprache und maximale Wortzahl. Mit „Profil speichern“ und „Auf Standard zurücksetzen“.
- **Speicherort `profiles/<anwendungsfall>.yaml`:** Das Profil überschreibt nur diese Felder (`PROFILE_FIELDS` in `core/config.py`). `configs/*.yaml` bleibt unverändert und ist der Standard. `profiles/` ist in `.gitignore`, weil dort echte Firmendaten stehen können.
- `load_config()` wendet das Profil automatisch an, also gilt es auch für die Kommandozeilen-Skripte. `load_config(name, use_profile=False)` liefert den reinen Standard.
- Vor dem Speichern wird das zusammengeführte Ergebnis gegen `EngineConfig` validiert. Ungültige Werte landen also nicht auf der Platte.

### Entscheidung

Die YAML-Datei wird bewusst nicht überschrieben: `yaml.safe_dump` würde die Kommentare in `configs/` löschen, und die Demo-Werte sollen im Repo erhalten bleiben. Die Trennung „Standard im Repo, eigene Werte lokal“ ist dieselbe wie bei `.env.example` und `.env`.

### Test

Mit Streamlit AppTest: Werte geändert und gespeichert, dann geprüft, dass `load_config` die neuen Werte liefert, der Standard unverändert ist und die Überschrift „eigenes Profil“ zeigt. Danach zurückgesetzt, die Datei war wieder weg. Leere Zeilen in den Fakten werden ignoriert.

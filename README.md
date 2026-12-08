# Outreach-Engine

**Personalisierte Erstnachrichten für Sales und Recruiting, in denen jede Aussage belegt ist.**

Recherche kostet Zeit, und Massen-Nachrichten klingen beliebig. Die Outreach-Engine recherchiert, schreibt und prüft mit drei Agenten. Heraus kommt ein **Entwurf**, in dem jeder Satz auf ein wörtliches Zitat aus einer Quelle zurückgeht. Es wird nichts automatisch versendet.

Sales und Recruiting nutzen **denselben Kern**. Der Unterschied liegt nur in einer YAML-Datei.

## Ablauf

```mermaid
flowchart LR
    IN["Eingabe<br/>Firmen-URL oder<br/>Stelle + Profil"] --> SRC["Quellen-Adapter<br/>Web / Text"]
    SRC --> R["Recherche-Agent<br/>Fakt + wörtliches Zitat"]
    R --> Q{"Zitat-Prüfung<br/>(Code, ohne KI)"}
    Q -- "nicht im Text" --> X["verworfen<br/>(sichtbar)"]
    Q -- "gefunden" --> W["Schreib-Agent<br/>jeder Satz nennt Fakt-IDs"]
    W --> L{"Formale Prüfung<br/>(Code, ohne KI)"}
    L --> C["Prüf-Agent<br/>jeder Satz gegen seine Zitate"]
    C -- "abgelehnt<br/>(max. 2 Runden)" --> W
    C -- "freigegeben" --> OUT["Entwurf"]
    C -- "nach 2 Runden<br/>noch Mängel" --> N["Sicherheitsnetz<br/>entfernt Unbelegtes"] --> OUT
```

| Stufe | Wer | Was |
|---|---|---|
| Quellen | Code | Website: Startseite und bis zu 3 relevante Unterseiten (über uns, Presse, Karriere …), Rechtstexte ausgeschlossen. Text: wird direkt zur Quelle. |
| Recherche | KI | Extrahiert Fakten **je Quelle**, jeweils mit **zeichengenau kopiertem Zitat**. |
| Zitat-Prüfung | **Code** | Steht das Zitat wirklich im Quelltext? Toleriert nur Typografie (Leerzeichen, Anführungszeichen, Groß/klein). Sonst wird der Fakt verworfen. |
| Schreiben | KI | Formuliert nach der Gliederung aus der Konfiguration, nur aus belegten Fakten. Jeder Satz nennt seine Fakt-IDs. Passung wird über **Brücken** gezeigt: ein Satz, der zwei Quellen verbindet, etwa eine Erfahrung aus dem Profil mit einer Aufgabe aus der Stelle. |
| Formale Prüfung | **Code** | Gibt es die Fakt-IDs? Hat jeder inhaltliche Satz einen Beleg? Zitiert jede Brücke zwei verschiedene Quellen? Steht **jede Zahl** in den Belegen? Stimmen Wortlimit, Anrede und Grußformel? |
| Prüfung | KI | Ein Aufruf **pro Satz**, erst Begründung, dann Urteil: belegt / unbelegt / Floskel / Regelverstoß. Eigene, enge Prüfaufträge für Brücken sowie für Anrede und Gruß. |
| Überarbeitung | KI | Abgelehnte Sätze gehen mit Begründung zurück an den Schreib-Agenten. Freigegebene Sätze bleiben freigegeben. |
| Sicherheitsnetz | **Code** | Was nach der letzten Runde noch abgelehnt ist, wird entfernt. |

**Prinzip:** Die KI schlägt vor, der Code garantiert. Dass keine unbelegte Aussage im Ergebnis landet, sichern deterministische Prüfungen. Das hängt nicht davon ab, wie gut das Modell gerade ist.

## Ein Kern, zwei Anwendungsfälle

```yaml
# configs/recruiting.yaml (Auszug)
inputs:
  - { name: job_description,   label: "Stellenbeschreibung",       kind: text }
  - { name: candidate_profile, label: "Kandidatenprofil (fiktiv)", kind: text }
goal: "Interesse an einem unverbindlichen 15-minütigen Telefonat wecken."
tone: "Sie-Form. Wertschätzend, konkret, keine Floskeln."
max_words: 140
forbidden:
  - "Annahmen über Wechselwillen, Privatleben, Alter, Herkunft oder Gesundheit"
```

Eingabefelder, Absender, Ziel, Ton, Länge, Gliederung, Recherche-Schwerpunkte, Verbote und Beispiel-Eingaben stehen in der Konfiguration. Die Oberfläche erzeugt ihre Formulare daraus. **Ein neuer Anwendungsfall braucht eine neue YAML-Datei und keinen neuen Code.**

**Eigenes Profil:** In der Oberfläche lassen sich unter „👤 Profil“ Absender, Absender-Fakten, Empfänger, Ziel, Ton, Sprache und Wortlimit anpassen. Gespeichert wird in `profiles/<anwendungsfall>.yaml` (nicht eingecheckt). Die Werte überschreiben die Standardwerte aus `configs/` und gelten auch für die Kommandozeile.

Auch der KI-Anbieter ist Konfiguration: `LLM_PROVIDER=ollama` (lokal, kostenlos) oder `anthropic` (Claude).

## Schnellstart

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
ollama pull qwen2.5:14b                 # lokales Modell (oder LLM_PROVIDER=anthropic in .env)
.venv/bin/streamlit run app.py          # http://localhost:8501
```

In der Seitenleiste unter **Gespeicherte Läufe** liegen drei Demo-Läufe (⭐). Sie lassen sich ohne Wartezeit öffnen.

### Kommandozeile und Tests

```bash
.venv/bin/python scripts/run_pipeline.py recruiting --example                   # erstes Beispiel
.venv/bin/python scripts/run_pipeline.py recruiting --example kundenservice     # data-engineer, frontend, kundenservice, schwache-passung
.venv/bin/python scripts/run_pipeline.py sales --url https://www.sipgate.de
.venv/bin/python tests/test_quotes.py        # Zitat-Prüfung, ohne KI
.venv/bin/python tests/test_code_checks.py   # Zahlen- und Brücken-Prüfung, ohne KI
.venv/bin/python tests/eval_checker.py       # Prüf-Agent gegen 29 Sätze mit bekanntem Soll-Ergebnis
```

## Ergebnisse (lokal, qwen2.5:14b)

- **Prüf-Agent gegen 29 Testsätze:** 25–26 korrekt. Die Prompt-Beispiele stammen bewusst aus einer anderen Branche, damit der Test nicht schönt. Die meisten Fehlurteile sind zu streng. Ein Fehler rutscht durch: ein Firmenname in einer Brücke, der nicht im Zitat steht.
- **Recruiting:** Die Nachricht stellt Unternehmen, Team, Aufgabe und Rahmenbedingungen vor und zeigt die Passung über eine belegte Brücke („40 Cron-Jobs nach Airflow migriert, genau diese Migration steht bei uns an“). Vollständig freigegeben nach einer Überarbeitung.
- **Sales:** Die Überarbeitung entfernt Zuspitzungen wie „genau die richtigen Bewerber“. Bei manchen Websites ist das kleine Modell als Prüfer zu streng, und das Sicherheitsnetz lässt nur Anrede und Bitte übrig. Die Oberfläche meldet das offen.
- Ein Lauf dauert lokal etwa 3–4 Minuten.

Die Entwicklung mit allen Iterationen, Messungen und Entscheidungen steht in **[DEVLOG.md](DEVLOG.md)**.

## Grenzen

- Kein JavaScript-Rendering: Seiten, die Inhalte nur per JavaScript laden, liefern wenig Text.
- Die Qualität der Prüfung hängt vom Modell ab. Ein größeres Modell sollte weniger korrekte Sätze ablehnen, gemessen ist das noch nicht. Der Wechsel ist reine Konfiguration.
- Recruiting arbeitet bewusst nur mit fiktiven Profilen. Es gibt kein Scraping von Personenprofilen.

## Projektstruktur

```
app.py        Streamlit-Oberfläche
core/         Kern: Modelle, Konfiguration, LLM-Anbindung, Zitat-Prüfung, Agenten, Pipeline
sources/      Quellen-Adapter (Website mit Cache, Text)
configs/      Ein YAML pro Anwendungsfall
examples/     Fiktive Eingaben (4 Recruiting-Paare aus Stelle und Profil)
demo/         Kuratierte Läufe für die Präsentation
scripts/      Kommandozeilen-Werkzeuge
tests/        Tests (ohne KI) und Bewertung des Prüf-Agenten
runs/         Protokoll jedes Laufs (JSON, nicht eingecheckt)
```

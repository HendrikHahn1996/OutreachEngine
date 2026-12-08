# Demo-Leitfaden fürs Interview

## Vorbereitung (5 Minuten vorher)

1. `ollama serve` läuft (oder die Ollama-App ist offen).
2. `.venv/bin/streamlit run app.py` starten und http://localhost:8501 öffnen.
3. Einmal einen Demo-Lauf laden, damit alles im Speicher ist.
4. Optional, falls ein Live-Lauf geplant ist: Das Modell einmal „aufwärmen“ mit `.venv/bin/python scripts/check_setup.py --api`. Der erste Aufruf lädt das Modell und dauert länger.
5. Den Editor mit `configs/recruiting.yaml` öffnen.

## Ablauf (ca. 5–7 Minuten)

### 1. Problem und Idee (30 s)

> „Recherche kostet Zeit, und personalisierte Massen-Nachrichten erfinden gern Dinge. Ich wollte ein System, bei dem **jede Aussage belegt** ist: drei Agenten (Recherche, Schreiben, Prüfen), dazu Prüfungen im Code, die nicht von der KI abhängen.“

### 2. Recruiting: der Normalfall (2 min)

- Seitenleiste: *Recruiting*, dann **⭐ Demo · belegte Direktansprache**, dann *Lauf laden*.
- **Links die Nachricht zeigen.** Sie folgt der Gliederung aus der YAML-Datei: Unternehmen, Team, Aufgabe, Passung, Rahmen. Alles mit konkreten Zahlen, keine Floskeln.
- **Rechts die Brücke aufklappen** („Sie haben … 40 Cron-Jobs nach Apache Airflow migriert – genau diese Migration steht auch bei uns an.“). Dort stehen zwei Zitate aus zwei Quellen, Profil und Stelle.
  > „Passung zeige ich, statt sie zu behaupten. ‚Passt perfekt‘ kann man nicht prüfen. Eine Brücke zwischen zwei Zitaten schon.“
- **Reiter „Verlauf“:** In Entwurf 1 hat der Schreib-Agent eine Kafka-Brücke mit „nutzen wir auch“ geschrieben, aber nur Profil-Fakten zitiert. Die **Prüfung im Code** hat sie ohne KI abgelehnt („Brücke ohne zweite Seite“).

### 3. Sales: Überarbeitung und Sicherheitsnetz (2 min)

- *Sales*, dann **⭐ Demo · Ueberarbeitung wirkt** (adstark.de).
  - Verlauf: „… die **genau die richtigen** Bewerber für Ihr Unternehmen finden kann“ wurde abgelehnt, Entwurf 2 ist auf die belegten Zahlen gekürzt.
- *Sales*, dann **⭐ Demo · Sicherheitsnetz greift** (sipgate.de).
  - Reiter *Fakten*: ein **verworfener Fakt**. Das Modell hat ein Zitat geliefert, das so nicht auf der Website steht, und die Zitat-Prüfung hat es gestoppt.
  - Die Nachricht hat am Ende keinen Inhalt mehr, und die Oberfläche sagt das offen.
  > „Das ist Absicht: Lieber eine leere Nachricht als eine erfundene Aussage gegenüber einem Kunden. Dass der Prüfer hier zu streng ist, liegt am kleinen lokalen Modell. Das habe ich gemessen, dazu gleich mehr.“

### 4. Plattformgedanke: ein neuer Anwendungsfall live (1–2 min)

`configs/recruiting.yaml` zeigen und erklären, dass das der ganze Unterschied zu Sales ist. Dann live eine neue Datei `configs/speaker.yaml` anlegen und die Seite neu laden: Der neue Anwendungsfall erscheint in der Seitenleiste, mit passenden Eingabefeldern.

```yaml
name: speaker
label: "Event – Speaker-Einladung"
description: "Einladung als Speaker für ein Meetup, belegt durch das Profil der Person."
inputs:
  - name: event_description
    label: "Event-Beschreibung"
    kind: text
  - name: speaker_profile
    label: "Profil der Person (fiktiv)"
    kind: text
examples:
  - name: meetup
    label: "Data Meetup Hamburg"
    values:
      event_description: "Data Meetup Hamburg, Thema im März: Datenqualität in Streaming-Pipelines. 80 Teilnehmende."
      speaker_profile: examples/recruiting/data-engineer_profil.md
sender:
  name: "Sam Weber"
  role: "Organisator"
  organization: "Data Meetup Hamburg (fiktiv)"
  facts:
    - statement: "Das Data Meetup Hamburg findet monatlich statt."
recipient: "Die Person aus dem Profil"
goal: "Die Person für einen 20-minütigen Vortrag gewinnen."
tone: "Sie-Form. Herzlich, konkret, kurz."
max_words: 110
fact_focus: ["Vortragsthemen und Erfahrungen der Person", "Thema und Rahmen des Events"]
forbidden: ["Honorarzusagen", "Annahmen über Verfügbarkeit"]
```

> „Kein neuer Code: Oberfläche, Agenten, Prüfungen und Protokoll funktionieren sofort.“

### 5. Wie ich die Qualität gemessen habe (1 min)

- `tests/eval_checker.py`: 29 Sätze mit bekanntem Soll-Ergebnis, die Fehlerfälle stammen aus echten Entwürfen. Ergebnis 25–26/29.
- **Datenleck selbst gefunden:** Meine Prompt-Beispiele stammten aus dem Demo-Fall, und dieselben Sätze standen im Test. Der Schreiber hat ein Beispiel sogar wörtlich kopiert. Jetzt kommen die Beispiele aus einer anderen Branche, und der Test misst ehrlich.
- **Grenze des Modells offen benannt:** Eine Brücke mit „bei FreshCart“ rutscht durch, obwohl die Firma nicht im Zitat steht. Was das kleine Modell nicht zuverlässig kann, wandert in den Code: Zitate, Zahlen, zwei Quellen pro Brücke.
- In [DEVLOG.md](DEVLOG.md) ist jede Prompt-Änderung gemessen, auch die, die es schlechter gemacht haben.

## Kernaussagen

- **Die KI schlägt vor, der Code garantiert.** Zitat-Prüfung, formale Prüfung und Sicherheitsnetz laufen ohne KI.
- **Zitat schlägt Zusammenfassung:** Recherche-Zusammenfassungen übertreiben („sehr gute Python-Kenntnisse“). Darum arbeiten Schreiber und Prüfer mit den Zitaten.
- **Fail-safe:** Ein falsches Ja des Prüfers ist teurer als ein falsches Nein.
- **Plattform statt Skript:** Anwendungsfall und KI-Anbieter sind Konfiguration.
- **Ein Mensch entscheidet:** Ergebnis ist immer ein Entwurf.

## Wahrscheinliche Fragen

| Frage | Antwort |
|---|---|
| Warum drei Agenten statt einem Prompt? | Getrennte Rollen: Der Schreiber soll gut schreiben, der Prüfer misstrauisch sein. In einem Prompt verwässert beides. Außerdem kann man jede Stufe einzeln messen und tauschen. |
| Warum ein Prüfaufruf pro Satz? | Ein Prüfer, der die ganze Nachricht sieht, urteilt nach Gesamteindruck und übersieht einzelne Wörter wie „umfassend“. |
| Was, wenn das Modell ein Zitat erfindet? | Die Zitat-Prüfung im Code verwirft den Fakt. Er ist im Reiter „Fakten“ durchgestrichen sichtbar. |
| Was, wenn die Aussage übertreibt, das Zitat aber echt ist? | Das war die wichtigste Erkenntnis (DEVLOG Schritt 2). Lösung: Schreiber und Prüfer arbeiten mit dem Zitat, nicht mit der Zusammenfassung. |
| Warum ist Sales manchmal leer? | Das kleine lokale Modell ist als Prüfer übervorsichtig. Die Sicherheit hängt nicht davon ab, die Nützlichkeit schon. Ein größeres Modell oder Claude ist eine Zeile in `.env`. |
| Wie skaliert das? | Recherche pro Firma ist unabhängig, also parallelisierbar. Die Website-Abrufe werden zwischengespeichert. Für den Betrieb fehlen Warteschlange, Freigabe-Workflow und CRM-Anbindung. |
| Datenschutz? | Im Recruiting nur fiktive Profile, kein Scraping von Personenprofilen. Lokal mit Ollama verlassen keine Daten den Rechner. Jeder Lauf hat ein Prüfprotokoll. |
| Was würdest du als Nächstes bauen? | Größeres Modell messen (gleiche Testfälle), Perspektivfehler gezielt prüfen („unser“ vs. Zielfirma), menschliche Freigabe mit Feedback, das als neue Testfälle zurückfließt. |

## Notfallplan

| Problem | Lösung |
|---|---|
| Ollama hängt oder ist langsam | Nur die Demo-Läufe zeigen. Die brauchen weder Modell noch Netz. |
| Kein Internet | Websites kommen aus `cache/web/`; „Website neu abrufen“ nicht anhaken. |
| Live-Lauf dauert zu lang | Währenddessen die Schritt-Anzeige erklären (welcher Agent gerade arbeitet), parallel die YAML zeigen. |

"""Schreib-Agent: formuliert den Entwurf ausschließlich aus bestätigten Fakten.

Ablauf:
1. Modell bekommt die Fakten MIT ihren Zitaten (Zitat schlägt Aussage, siehe DEVLOG Schritt 2)
   und die Vorgaben aus der Konfiguration (Ziel, Ton, Wortlimit, Verbote).
2. Es liefert den Entwurf als Liste von Sätzen; jeder Faktsatz nennt seine Fakt-IDs.
3. Der Code prüft formale Regeln ohne KI (`lint`): unbekannte IDs, Faktsätze ohne Beleg,
   Wortlimit. Diese Mängel gehen in Schritt 4 direkt an den Prüf-Agenten bzw. in die Überarbeitung.

Für die Überarbeitung (Schritt 4) nimmt `write` optional den vorigen Entwurf und das Feedback entgegen.
"""

from __future__ import annotations

from core.config import EngineConfig
from core.llm import structured_call
from core.models import Draft, DraftOutput, Fact

SYSTEM_PROMPT = """Du schreibst kurze, persönliche Erstnachrichten. Du arbeitest wie ein Journalist mit Quellenpflicht.

Harte Regeln:
- Jede inhaltliche Aussage über den Empfänger, seine Firma oder den Absender muss durch die mitgelieferten Fakten gedeckt sein.
- Maßgeblich ist das ZITAT eines Fakts, nicht seine Zusammenfassung. Geht die Zusammenfassung über das Zitat hinaus, gilt nur das Zitat.
- Keine Übertreibungen, keine Bewertungen, die nicht im Zitat stehen (z. B. "sehr gute", "führend", "beeindruckend").
- Kein Wissen von außerhalb der Fakten. Keine Annahmen über Bedürfnisse, Probleme oder Absichten des Empfängers.
- Jeder Satz ist ein eigener Eintrag in `claims`.
  - kind="fact_based": inhaltlicher Satz, `fact_ids` enthält ALLE Fakt-IDs, auf die er sich stützt (mindestens eine).
  - kind="greeting": Anrede oder Grußformel, ohne inhaltliche Behauptung, `fact_ids` darf leer sein.
  - kind="call_to_action": die konkrete Bitte (z. B. um ein Gespräch), ohne inhaltliche Behauptung, `fact_ids` darf leer sein.
- Wähle wenige, aber die spezifischsten Fakten. Lieber zwei konkrete Bezüge als fünf allgemeine.
- Konkret heißt: Nenne Details aus den Zitaten (Zahlen, Projekte, Technologien, Namen). Ein Satz wie "Ihre Erfahrung passt gut zu uns" ohne Detail ist eine Floskel.
- Keine Schlussfolgerungen über Passung oder Nutzen ("passt zu", "entspricht", "genau das, was wir suchen", "könnte Ihnen helfen"). Stelle die belegten Fakten nebeneinander – die Verbindung erkennt der Leser selbst.
  Gut: "Sie haben 40 Cron-Jobs nach Airflow migriert. Genau diese Migration steht bei uns als Nächstes an." (wenn beides belegt ist)
  Schlecht: "Ihre Airflow-Erfahrung passt perfekt zu unserer Stelle."
- Lieber ein Satz weniger als ein unbelegter Satz.
- Aufbau: Anrede (greeting) – 2 bis 4 inhaltliche Sätze (fact_based) – eine konkrete Bitte (call_to_action) – Grußformel mit dem Namen des Absenders (greeting).
- Achte auf korrekte Grammatik und Rechtschreibung.
- Schreibe auf {language}."""

USER_TEMPLATE = """Absender: {sender_name}, {sender_role}, {sender_org}
Empfänger: {recipient}
Ziel der Nachricht: {goal}
Ton: {tone}
Länge: höchstens {max_words} Wörter (ohne Betreff)

Verboten (darf nie vorkommen):
{forbidden}

Verfügbare Fakten (nur diese darfst du verwenden):
{facts}
{revision}
Schreibe einen Betreff und die Nachricht."""

REVISION_TEMPLATE = """
Dein vorheriger Entwurf wurde geprüft und muss überarbeitet werden.

Vorheriger Entwurf:
{previous}

Feedback:
{feedback}

So behebst du die Punkte:
- "unsupported" (unbelegt): Kürze den Satz auf das, was die Zitate hergeben, oder streiche ihn.
- "generic" (Floskel): Ersetze ihn durch ein konkretes Detail aus den Fakten oder streiche ihn.
- "violation" (Regelverstoß, z. B. falsche Anrede): FORMULIERE UM, damit die Regel erfüllt ist. Nicht streichen.
  Beispiel: "Hallo Mira," wird bei Sie-Form zu "Guten Tag Frau Feldmann,".
- Freigegebene Sätze übernimmst du wortgleich.
- Anrede am Anfang und Grußformel mit Namen am Ende müssen immer vorhanden sein.
"""

LANG = {"de": "Deutsch", "en": "Englisch"}


def format_facts(facts: list[Fact]) -> str:
    lines = []
    for f in facts:
        if f.origin == "sender":
            lines.append(f"[{f.id}] (Absender) {f.statement}")
        else:
            lines.append(f"[{f.id}] {f.statement}\n     Zitat: „{f.quote}“")
    return "\n".join(lines)


def format_draft(draft: Draft) -> str:
    lines = [f"Betreff: {draft.subject}"]
    for i, c in enumerate(draft.claims):
        ids = ", ".join(c.fact_ids) if c.fact_ids else c.kind
        lines.append(f"({i}) {c.text}  [{ids}]")
    return "\n".join(lines)


def lint(draft: Draft, facts: list[Fact], config: EngineConfig) -> list[str]:
    """Formale Prüfung ohne KI."""
    known = {f.id for f in facts}
    issues: list[str] = []
    for i, c in enumerate(draft.claims):
        unknown = [fid for fid in c.fact_ids if fid not in known]
        if unknown:
            issues.append(f"Satz ({i}) verweist auf unbekannte Fakt-IDs: {', '.join(unknown)}")
        if c.kind == "fact_based" and not c.fact_ids:
            issues.append(f"Satz ({i}) ist inhaltlich, nennt aber keinen Fakt: „{c.text}“")
    if draft.word_count > config.max_words:
        issues.append(f"Nachricht hat {draft.word_count} Wörter, erlaubt sind {config.max_words}")
    if not any(c.kind == "call_to_action" for c in draft.claims):
        issues.append("Es fehlt ein Call-to-Action (konkrete Bitte)")
    if not draft.claims or draft.claims[0].kind != "greeting":
        issues.append("Es fehlt die Anrede am Anfang")
    if len(draft.claims) < 2 or draft.claims[-1].kind != "greeting":
        issues.append(f"Es fehlt die Grußformel mit dem Namen {config.sender.name} am Ende")
    elif config.sender.name.split()[-1] not in draft.claims[-1].text:
        issues.append(f"Die Grußformel am Ende muss den Namen {config.sender.name} enthalten")
    return issues


def write(
    config: EngineConfig,
    facts: list[Fact],
    *,
    previous: Draft | None = None,
    feedback: list[str] | None = None,
) -> Draft:
    revision = ""
    if previous is not None:
        revision = REVISION_TEMPLATE.format(
            previous=format_draft(previous),
            feedback="\n".join(f"- {f}" for f in (feedback or [])),
        )

    user = USER_TEMPLATE.format(
        sender_name=config.sender.name,
        sender_role=config.sender.role,
        sender_org=config.sender.organization,
        recipient=config.recipient,
        goal=config.goal,
        tone=config.tone,
        max_words=config.max_words,
        forbidden="\n".join(f"- {f}" for f in config.forbidden) or "- (nichts)",
        facts=format_facts(facts),
        revision=revision,
    )
    output = structured_call(SYSTEM_PROMPT.format(language=LANG[config.language]), user, DraftOutput)

    draft = Draft(
        round=(previous.round + 1) if previous else 1,
        subject=output.subject,
        claims=output.claims,
    )
    draft.lint = lint(draft, facts, config)
    return draft

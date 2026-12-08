"""Prüf-Agent: bewertet jeden Satz des Entwurfs einzeln gegen die Zitate seiner Fakten.

Zwei Ebenen:
1. Code (ohne KI): inhaltlicher Satz ohne gültige Fakt-ID -> sofort "unsupported".
2. Sprachmodell: ein eigener Aufruf pro Satz. Es sieht nur den Satz, die Zitate der
   genannten Fakten und die Regeln der Konfiguration – nicht die Zusammenfassungen
   des Recherche-Agenten (die können übertreiben, siehe DEVLOG Schritt 2).

Ein Satz pro Aufruf, weil ein Prüfer, der die ganze Nachricht auf einmal sieht,
sich leichter vom Gesamteindruck leiten lässt und einzelne Wörter übersieht.
"""

from __future__ import annotations

import re

from core.config import EngineConfig
from core.llm import structured_call
from core.models import Claim, ClaimCheckOutput, Draft, Fact, Review, Verdict

SYSTEM_PROMPT = """Du bist ein strenger Faktenprüfer. Du prüfst EINEN Satz aus einer Erstnachricht.

Du bekommst den Satz, die Belege (wörtliche Zitate aus Quellen bzw. Angaben des Absenders) und die Regeln.
Prüfe jedes Wort des Satzes:
- Jede Tatsachenbehauptung muss in den Belegen stehen. Sinngemäß reicht, Erweiterungen nicht.
- Wertungen und Verstärkungen ("umfassend", "sehr gut", "führend", "nahtlos", "gut integriert") sind nur erlaubt, wenn sie wörtlich im Beleg stehen.
- Was nicht in den Belegen steht, ist unbelegt – auch wenn es plausibel oder vermutlich wahr ist.

Urteile:
- supported: vollständig gedeckt und regelkonform.
- unsupported: mindestens ein Teil ist nicht durch die Belege gedeckt.
- generic: austauschbare Floskel ohne konkreten Bezug (könnte in jeder Nachricht stehen).
- violation: verstößt gegen eine Verbotsregel oder die Ton-Vorgaben.

Im Zweifel ist ein Satz NICHT supported. Begründe kurz und nenne das konkrete Wort oder die Stelle."""

# Eigener, enger Auftrag für Anrede, Grußformel und Bitte: Sie enthalten keine Fakten,
# also wird nur Form und Ton geprüft. Ein kleines Modell bewertet sonst Namen als "unbelegt".
FRAME_SYSTEM_PROMPT = """Du prüfst die Anrede, Grußformel oder Bitte einer Erstnachricht. Du prüfst NUR zwei Dinge:

1. Ton: Passt der Satz zur Ton-Vorgabe? Bei Sie-Form ist eine Anrede mit Vorname allein ("Hallo Tom") ein Verstoß; "Guten Tag Herr Kaiser" oder "Sehr geehrte Frau Yilmaz" ist korrekt.
2. Neue Behauptungen: Enthält der Satz eine Tatsachenbehauptung über Empfänger, Firma oder Angebot, die nicht in den Belegen steht?

Namen, Anreden, Grußformeln, die Vorstellung des Absenders und eine Bitte um ein Gespräch sind KEINE Tatsachenbehauptungen. Sie brauchen keinen Beleg.

Urteile:
- supported: Ton passt, keine unbelegte Behauptung.
- violation: Ton-Vorgabe oder Verbotsregel verletzt.
- unsupported: enthält eine unbelegte Tatsachenbehauptung.
- generic: (hier nicht verwenden)"""

# Eigener, enger Auftrag für Brücken: vier konkrete Fragen statt allgemeiner Regeln, plus Beispiele.
# Mit allgemeinen Regeln hielt das kleine Modell "genau diese Migration" für ein Pauschalurteil.
MATCH_SYSTEM_PROMPT = """Du prüfst eine BRÜCKE aus einer Erstnachricht. Eine Brücke verbindet zwei Seiten aus zwei
verschiedenen Quellen, z. B. eine Erfahrung aus dem Kandidatenprofil mit einer Aufgabe aus der Stellenbeschreibung,
oder einen Fakt der Zielfirma mit einem Angebot des Absenders.

Beantworte in deiner Begründung nacheinander diese vier Fragen:
1. Linke Seite: Ist jede Tatsache der ersten Seite durch ein Zitat gedeckt? Auch Firmennamen, Orte und Zeiträume
   ("bei Firma X", "seit 2021") müssen im Zitat stehen.
2. Rechte Seite: Ist jede Tatsache der zweiten Seite durch ein Zitat gedeckt? (gleiche Strenge)
3. Gleiche Sache: Nenne das Wort für die Gemeinsamkeit (dasselbe Werkzeug, dieselbe Tätigkeit) und prüfe, ob es in
   BEIDEN Zitaten vorkommt. Kommt es nur in einem Zitat vor, ist die Antwort nein.
   Branche oder Datenart dürfen sich unterscheiden.
4. Pauschalurteil: Enthält der Satz ein Urteil über die Person oder Eignung wie "perfekt", "ideal",
   "genau die Richtige", "hervorragend geeignet", "die beste Lösung"?
   KEINE Pauschalurteile sind sachliche Verbindungswörter wie "genau diese Aufgabe", "ebenfalls", "auch bei uns",
   "dasselbe", "steht bei uns an".

Beispiele (bewusst aus einer anderen Branche):
- "Sie haben ein Kassensystem in 12 Filialen eingeführt – genau diese Einführung steht bei uns in allen Märkten an."
  Zitate: „Einführung eines Kassensystems in 12 Filialen“ / „Du führst unser neues Kassensystem in allen Märkten ein“
  → supported (beide Seiten belegt, gleiche Tätigkeit: Kassensystem einführen, kein Pauschalurteil)
- "Sie haben eine Lagerplanung mit SAP aufgebaut; auch bei uns läuft die Lagerplanung über SAP."
  Zitate: „Aufbau der Lagerplanung in SAP für Tiefkühlware“ / „Unsere Lagerplanung für Frischware läuft über SAP“
  → supported (Gemeinsamkeit: Lagerplanung mit SAP; dass die Ware verschieden ist, ist egal)
- "Sie haben Erfahrung mit SAP; wir setzen SAP ebenfalls ein."
  Zitate: „Kenntnisse in SAP“ / „Erfahrung mit SAP ist wünschenswert“
  → unsupported (rechte Seite: Das Zitat verlangt Erfahrung mit SAP, sagt aber nicht, dass die Firma SAP einsetzt)
- "Ihre Kassen-Erfahrung passt perfekt zu unserer Stelle." → unsupported (Pauschalurteil "passt perfekt")
- "Mit Ihrer Excel-Erfahrung sind Sie genau richtig für unsere Personalplanung." → unsupported (Excel und
  Personalplanung sind verschiedene Dinge, und "genau richtig" ist ein Pauschalurteil)

Urteil: supported nur, wenn 1 und 2 ja, 3 ja und 4 nein. Sonst unsupported."""

USER_TEMPLATE = """Ton-Vorgabe: {tone}
Verboten:
{forbidden}

Gesamte Nachricht (nur als Kontext):
{full_text}

Zu prüfender Satz ({kind}):
„{sentence}“

Belege für diesen Satz:
{evidence}"""

FRAME_KINDS = ("greeting", "call_to_action")

KIND_LABEL = {
    "fact_based": "inhaltlicher Satz",
    "match": "BRÜCKE zwischen zwei Quellen",
    "greeting": "Anrede oder Grußformel",
    "call_to_action": "Bitte / Call-to-Action",
}


def _evidence(claim: Claim, facts: list[Fact], facts_by_id: dict[str, Fact], config: EngineConfig) -> str:
    cited = [facts_by_id[fid] for fid in claim.fact_ids if fid in facts_by_id]
    if claim.kind in FRAME_KINDS:
        # Anrede/Gruß/Bitte: dürfen den Absender vorstellen und den Empfänger mit Namen ansprechen.
        # Dafür alle Fakten als Kontext (die Namen stehen in den Aussagen der Recherche).
        cited = facts
    if not cited:
        return "(keine Belege)"
    lines = []
    for f in cited:
        if f.origin == "sender":
            lines.append(f"[{f.id}] Angabe des Absenders: {f.statement}")
        elif claim.kind not in FRAME_KINDS:
            # Nur das Zitat zählt – aber mit Herkunft, damit "wir"/"unsere" auf der Firmenseite
            # dem richtigen Unternehmen zugeordnet werden kann und Brücken beide Seiten erkennen.
            lines.append(f"[{f.id}] Zitat aus {config.source_label(f.source_url)}: „{f.quote}“")
        else:
            lines.append(f"[{f.id}] {f.statement}")
    return "\n".join(lines)


def _code_check(claim: Claim, facts_by_id: dict[str, Fact]) -> str | None:
    """Formale Prüfung ohne KI. Gibt eine Begründung zurück, wenn der Satz durchfällt."""
    if claim.kind in FRAME_KINDS:
        return None
    valid = [fid for fid in claim.fact_ids if fid in facts_by_id]
    if not valid:
        return "Inhaltlicher Satz ohne gültige Fakt-ID."
    if claim.kind == "match":
        origins = {facts_by_id[fid].source_url for fid in valid}
        if len(origins) < 2:
            return "Brücke ohne zweite Seite: Die Belege stammen alle aus derselben Quelle."
    evidence = " ".join(facts_by_id[fid].quote for fid in valid)
    missing = numbers_in(claim.text) - numbers_in(evidence)
    if missing:
        return f"Zahl(en) nicht in den Belegen: {', '.join(sorted(missing))}"
    return None


_NUMBER = re.compile(r"\d[\d.,]*\d|\d")


def numbers_in(text: str) -> set[str]:
    """Alle Zahlen eines Textes, ohne Tausender-/Dezimaltrennzeichen ("40.000" == "40000")."""
    return {re.sub(r"[.,]", "", n) for n in _NUMBER.findall(text)}


def _key(claim: Claim) -> tuple[str, tuple[str, ...]]:
    return claim.text.strip(), tuple(sorted(claim.fact_ids))


def approved_keys(draft: Draft, review: Review) -> set[tuple[str, tuple[str, ...]]]:
    return {_key(draft.claims[v.claim_index]) for v in review.verdicts if v.status == "supported"}


def check(
    config: EngineConfig,
    facts: list[Fact],
    draft: Draft,
    already_approved: set[tuple[str, tuple[str, ...]]] | None = None,
) -> Review:
    """Prüft jeden Satz. Sätze, die in einer früheren Runde unverändert (gleicher Text,
    gleiche Belege) freigegeben wurden, werden übernommen statt neu geprüft – sonst kann
    ein schwankendes Modell einen bereits freigegebenen Satz in der nächsten Runde kippen."""
    already_approved = already_approved or set()
    facts_by_id = {f.id: f for f in facts}
    full_text = "\n".join(c.text for c in draft.claims)
    forbidden = "\n".join(f"- {f}" for f in config.forbidden) or "- (nichts)"

    verdicts: list[Verdict] = []
    for i, claim in enumerate(draft.claims):
        problem = _code_check(claim, facts_by_id)
        if problem:
            verdicts.append(Verdict(claim_index=i, status="unsupported", reason=problem, checked_by="code"))
            continue
        if _key(claim) in already_approved:
            verdicts.append(Verdict(claim_index=i, status="supported",
                                    reason="In einer früheren Runde unverändert freigegeben.", checked_by="code"))
            continue
        system = {"match": MATCH_SYSTEM_PROMPT}.get(
            claim.kind, FRAME_SYSTEM_PROMPT if claim.kind in FRAME_KINDS else SYSTEM_PROMPT
        )
        out = structured_call(
            system,
            USER_TEMPLATE.format(
                tone=config.tone,
                forbidden=forbidden,
                full_text=full_text,
                kind=KIND_LABEL[claim.kind],
                sentence=claim.text,
                evidence=_evidence(claim, facts, facts_by_id, config),
            ),
            ClaimCheckOutput,
            effort="high",
        )
        verdicts.append(Verdict(claim_index=i, status=out.status, reason=out.reasoning))

    return Review(round=draft.round, verdicts=verdicts, draft_issues=list(draft.lint))


def feedback_for(draft: Draft, review: Review) -> list[str]:
    """Übersetzt das Prüfergebnis in konkrete Anweisungen für die Überarbeitung."""
    items = [f"Gesamter Entwurf: {issue}" for issue in review.draft_issues]
    for v in review.rejected:
        sentence = draft.claims[v.claim_index].text
        items.append(f"Satz ({v.claim_index}) „{sentence}“ – {v.status}: {v.reason}")
    return items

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

from core.config import EngineConfig
from core.llm import structured_call
from core.models import Claim, ClaimCheckOutput, Draft, Fact, Review, Verdict

SYSTEM_PROMPT = """Du bist ein strenger Faktenprüfer. Du prüfst EINEN Satz aus einer Erstnachricht.

Du bekommst den Satz, die Belege (wörtliche Zitate aus Quellen bzw. Angaben des Absenders) und die Regeln.
Prüfe jedes Wort des Satzes:
- Jede Tatsachenbehauptung muss in den Belegen stehen. Sinngemäß reicht, Erweiterungen nicht.
- Wertungen und Verstärkungen ("umfassend", "sehr gut", "genau", "führend", "nahtlos", "gut integriert") sind nur erlaubt, wenn sie wörtlich im Beleg stehen.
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

1. Ton: Passt der Satz zur Ton-Vorgabe? Bei Sie-Form ist eine Anrede mit Vorname allein ("Hallo Mira") ein Verstoß; "Guten Tag Frau Feldmann" oder "Sehr geehrter Herr Salmon" ist korrekt.
2. Neue Behauptungen: Enthält der Satz eine Tatsachenbehauptung über Empfänger, Firma oder Angebot, die nicht in den Belegen steht?

Namen, Anreden, Grußformeln, die Vorstellung des Absenders und eine Bitte um ein Gespräch sind KEINE Tatsachenbehauptungen. Sie brauchen keinen Beleg.

Urteile:
- supported: Ton passt, keine unbelegte Behauptung.
- violation: Ton-Vorgabe oder Verbotsregel verletzt.
- unsupported: enthält eine unbelegte Tatsachenbehauptung.
- generic: (hier nicht verwenden)"""

USER_TEMPLATE = """Ton-Vorgabe: {tone}
Verboten:
{forbidden}

Gesamte Nachricht (nur als Kontext):
{full_text}

Zu prüfender Satz ({kind}):
„{sentence}“

Belege für diesen Satz:
{evidence}"""

KIND_LABEL = {
    "fact_based": "inhaltlicher Satz",
    "greeting": "Anrede oder Grußformel",
    "call_to_action": "Bitte / Call-to-Action",
}


def _evidence(claim: Claim, facts: list[Fact], facts_by_id: dict[str, Fact]) -> str:
    cited = [facts_by_id[fid] for fid in claim.fact_ids if fid in facts_by_id]
    if claim.kind != "fact_based":
        # Anrede/Gruß/Bitte: dürfen den Absender vorstellen und den Empfänger mit Namen ansprechen.
        # Dafür alle Fakten als Kontext (die Namen stehen in den Aussagen der Recherche).
        cited = facts
    if not cited:
        return "(keine Belege)"
    lines = []
    for f in cited:
        if f.origin == "sender":
            lines.append(f"[{f.id}] Angabe des Absenders: {f.statement}")
        elif claim.kind == "fact_based":
            # Nur das Zitat zählt – aber mit Herkunft, damit "wir"/"unsere" auf der Firmenseite
            # dem richtigen Unternehmen zugeordnet werden kann.
            lines.append(f"[{f.id}] Zitat aus {f.source_url}: „{f.quote}“")
        else:
            lines.append(f"[{f.id}] {f.statement}")
    return "\n".join(lines)


def _code_check(claim: Claim, facts_by_id: dict[str, Fact]) -> str | None:
    """Formale Prüfung ohne KI. Gibt eine Begründung zurück, wenn der Satz durchfällt."""
    if claim.kind != "fact_based":
        return None
    valid = [fid for fid in claim.fact_ids if fid in facts_by_id]
    if not valid:
        return "Inhaltlicher Satz ohne gültige Fakt-ID."
    return None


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
        system = SYSTEM_PROMPT if claim.kind == "fact_based" else FRAME_SYSTEM_PROMPT
        out = structured_call(
            system,
            USER_TEMPLATE.format(
                tone=config.tone,
                forbidden=forbidden,
                full_text=full_text,
                kind=KIND_LABEL[claim.kind],
                sentence=claim.text,
                evidence=_evidence(claim, facts, facts_by_id),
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

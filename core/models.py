"""Datenmodelle der Outreach-Engine.

Zwei Arten von Modellen:
- *Output-Schemas* (…Output): das, was ein Agent per Structured Output liefern muss.
  Bewusst schlank, ohne Defaults, damit das JSON-Schema für das Modell eindeutig ist.
- *Domänenmodelle*: das, womit die Pipeline intern arbeitet (mit IDs, Prüfstatus usw.).

Die zentrale Idee: Jede Aussage im Entwurf (Claim) verweist auf Fakt-IDs,
jeder Fakt trägt ein wörtliches Zitat und die URL seiner Quelle.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Quellen
# ---------------------------------------------------------------------------


class Source(BaseModel):
    """Ein abgerufenes Dokument (Webseite oder eingefügter Text)."""

    id: str = Field(description="z. B. 'Q1'")
    url: str = Field(description="URL oder Pseudo-URL wie 'input:job_description'")
    title: str
    text: str = Field(description="Bereinigter Volltext, gegen den Zitate geprüft werden")
    truncated: bool = Field(default=False, description="True, wenn der Text für das Modell gekürzt wurde")


# ---------------------------------------------------------------------------
# Recherche-Agent
# ---------------------------------------------------------------------------


class FactCandidate(BaseModel):
    """Ein Fakt, wie ihn der Recherche-Agent vorschlägt (noch ungeprüft)."""

    statement: str = Field(description="Die Aussage in eigenen Worten, ein Satz")
    quote: str = Field(description="Wörtliches Zitat aus der Quelle, das die Aussage belegt")
    source_id: str = Field(description="ID der Quelle, aus der das Zitat stammt, z. B. 'Q1'")


class ResearchOutput(BaseModel):
    facts: list[FactCandidate]


class Fact(BaseModel):
    """Ein Fakt in der Pipeline: mit ID, Quelle und Ergebnis der Zitat-Prüfung."""

    id: str = Field(description="z. B. 'F1' (recherchiert) oder 'S1' (Absender, aus der Konfiguration)")
    statement: str
    quote: str
    source_id: str
    source_url: str
    origin: Literal["research", "sender"] = "research"
    quote_verified: bool = Field(
        default=False,
        description="True, wenn das Zitat wörtlich im Quelltext gefunden wurde (deterministisch geprüft)",
    )


# ---------------------------------------------------------------------------
# Schreib-Agent
# ---------------------------------------------------------------------------

ClaimKind = Literal["fact_based", "match", "greeting", "call_to_action"]


class Claim(BaseModel):
    """Ein Satz des Entwurfs und die Fakten, auf die er sich stützt."""

    text: str
    kind: ClaimKind = Field(
        description="'fact_based' braucht mindestens eine Fakt-ID; "
        "'match' (Brücke) verbindet Fakten aus mindestens zwei verschiedenen Quellen, die dieselbe Sache betreffen; "
        "Gruß und Call-to-Action dürfen ohne Fakt-ID auskommen"
    )
    fact_ids: list[str]


class DraftOutput(BaseModel):
    subject: str
    claims: list[Claim]


class Draft(DraftOutput):
    round: int = Field(description="1 = erster Entwurf, 2+ = Überarbeitung nach Prüfung")
    lint: list[str] = Field(
        default=[],
        description="Formale Mängel, die der Code ohne KI gefunden hat (unbekannte IDs, Wortlimit …)",
    )

    @property
    def body(self) -> str:
        return " ".join(c.text for c in self.claims)

    @property
    def word_count(self) -> int:
        return len(self.body.split())


# ---------------------------------------------------------------------------
# Prüf-Agent
# ---------------------------------------------------------------------------

VerdictStatus = Literal["supported", "unsupported", "generic", "violation"]

STATUS_LABEL = {
    "supported": "belegt",
    "unsupported": "unbelegt",
    "generic": "Floskel",
    "violation": "Regelverstoß",
}


class ClaimCheckOutput(BaseModel):
    """Antwort des Prüf-Agenten zu genau einem Satz. Begründung steht bewusst VOR dem Urteil."""

    reasoning: str = Field(
        description="Vergleiche den Satz Wort für Wort mit den Zitaten. Welche Teile sind gedeckt, welche nicht?"
    )
    status: VerdictStatus = Field(
        description="supported = vollständig durch die Zitate gedeckt; "
        "unsupported = enthält mindestens eine Behauptung oder Wertung, die nicht in den Zitaten steht; "
        "generic = austauschbare Floskel ohne konkreten Bezug; "
        "violation = verstößt gegen eine Verbotsregel oder die Ton-Vorgaben"
    )


class Verdict(BaseModel):
    claim_index: int = Field(description="Index des Satzes im Entwurf (0-basiert)")
    status: VerdictStatus
    reason: str
    checked_by: Literal["llm", "code"] = Field(
        default="llm", description="code = formale Prüfung ohne KI, llm = Prüf-Agent"
    )


class Review(BaseModel):
    round: int
    verdicts: list[Verdict]
    draft_issues: list[str] = Field(default=[], description="Mängel, die den ganzen Entwurf betreffen (lint)")

    @property
    def approved(self) -> bool:
        return not self.draft_issues and all(v.status == "supported" for v in self.verdicts)

    @property
    def rejected(self) -> list[Verdict]:
        return [v for v in self.verdicts if v.status != "supported"]


# ---------------------------------------------------------------------------
# Ein kompletter Lauf (wird als JSON gespeichert = Prüfprotokoll)
# ---------------------------------------------------------------------------


class RunResult(BaseModel):
    config_name: str
    inputs: dict[str, str]
    model: str
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    duration_s: float | None = None
    sources: list[Source] = []
    facts: list[Fact] = []
    rejected_facts: list[Fact] = Field(default=[], description="Fakten, deren Zitat nicht im Quelltext stand")
    drafts: list[Draft] = []
    reviews: list[Review] = []

    @property
    def final_draft(self) -> Draft | None:
        return self.drafts[-1] if self.drafts else None

    @property
    def final_review(self) -> Review | None:
        return self.reviews[-1] if self.reviews else None

    @property
    def approved(self) -> bool:
        return bool(self.reviews) and self.reviews[-1].approved

    def safe_claims(self) -> list[Claim]:
        """Sicherheitsnetz: nur die Sätze des letzten Entwurfs, die die Prüfung bestanden haben.

        Ist die Überarbeitung nach allen Runden nicht fehlerfrei, landet so trotzdem
        keine unbelegte Aussage im Output.
        """
        draft, review = self.final_draft, self.final_review
        if draft is None or review is None:
            return []
        ok = {v.claim_index for v in review.verdicts if v.status == "supported"}
        return [c for i, c in enumerate(draft.claims) if i in ok]

"""Recherche-Agent: extrahiert Fakten mit wörtlichem Zitat aus den Quellen.

Ablauf:
1. Modell schlägt Fakten vor (Aussage + Zitat + Quellen-ID).
2. Code prüft jedes Zitat deterministisch gegen den Quelltext (core/quotes.py).
3. Nur bestätigte Fakten gehen weiter; der Rest landet sichtbar in `rejected`.
4. Absender-Fakten aus der Konfiguration kommen als S1, S2 … dazu.
"""

from __future__ import annotations

from core.config import EngineConfig
from core.llm import structured_call
from core.models import Fact, ResearchOutput, Source
from core.quotes import quote_in_text

SYSTEM_PROMPT = """Du bist ein sorgfältiger Rechercheur. Du extrahierst überprüfbare Fakten aus Quellen.

Regeln:
- Jeder Fakt braucht ein Zitat, das du ZEICHENGENAU aus der Quelle kopierst. Nichts umformulieren, nichts übersetzen, nichts zusammenfügen.
- Das Zitat ist kurz: ein Satz oder Satzteil, höchstens etwa 25 Wörter.
- Die Aussage (statement) gibt nur wieder, was das Zitat belegt. Keine Schlussfolgerungen, keine Bewertungen, kein Wissen von außerhalb der Quellen.
- Ein Fakt pro Aussage. Keine Dopplungen.
- Bevorzuge konkrete, spezifische Fakten (Zahlen, Namen, Projekte, Technologien) vor allgemeinen Werbeaussagen.
- source_id ist die ID der Quelle, aus der das Zitat stammt.
- Schreibe die Aussagen auf {language}."""

USER_TEMPLATE = """Anwendungsfall: {description}
Empfänger der späteren Nachricht: {recipient}
Ziel der Nachricht: {goal}

Achte besonders auf:
{focus}

Liefere aus dieser Quelle zwischen {min_facts} und {max_facts} Fakten. Gehe die Schwerpunkte einzeln durch –
zu jedem Schwerpunkt, zu dem die Quelle etwas sagt, mindestens ein Fakt.

Quelle:
{sources}"""

LANG = {"de": "Deutsch", "en": "Englisch"}


def _format_sources(sources: list[Source]) -> str:
    return "\n\n".join(
        f'<quelle id="{s.id}" url="{s.url}" titel="{s.title}">\n{s.text}\n</quelle>' for s in sources
    )


def sender_facts(config: EngineConfig) -> list[Fact]:
    return [
        Fact(
            id=f"S{i}",
            statement=f.statement,
            quote=f.statement,
            source_id="config",
            source_url=f"config:{config.name}",
            origin="sender",
            quote_verified=True,
        )
        for i, f in enumerate(config.sender.facts, start=1)
    ]


def research(config: EngineConfig, sources: list[Source]) -> tuple[list[Fact], list[Fact]]:
    """Gibt (bestätigte Fakten inkl. Absender-Fakten, abgelehnte Fakten) zurück.

    Ein Aufruf PRO QUELLE: Bekommt das Modell alle Quellen auf einmal, übersieht es bei
    langen Schwerpunkt-Listen ganze Bereiche (z. B. fehlten Aufgaben und Gehaltsband der Stelle).
    min_facts/max_facts gelten daher je Quelle.
    """
    candidates = []
    for source in sources:
        user = USER_TEMPLATE.format(
            description=config.description,
            recipient=config.recipient,
            goal=config.goal,
            focus="\n".join(f"- {f}" for f in config.fact_focus),
            min_facts=config.min_facts,
            max_facts=config.max_facts,
            sources=_format_sources([source]),
        )
        output = structured_call(SYSTEM_PROMPT.format(language=LANG[config.language]), user, ResearchOutput)
        for c in output.facts[: config.max_facts]:
            candidates.append(c.model_copy(update={"source_id": source.id}))

    by_id = {s.id: s for s in sources}
    verified: list[Fact] = []
    rejected: list[Fact] = []
    seen_quotes: set[str] = set()

    for candidate in candidates:
        source = by_id.get(candidate.source_id)
        ok = source is not None and quote_in_text(candidate.quote, source.text)
        # Fallback: Quellen-ID verwechselt, Zitat steht aber in einer anderen Quelle
        if not ok:
            source = next((s for s in sources if quote_in_text(candidate.quote, s.text)), source)
            ok = source is not None and quote_in_text(candidate.quote, source.text)

        key = candidate.quote.strip().lower()
        if ok and key in seen_quotes:
            continue
        seen_quotes.add(key)

        fact = Fact(
            id="",
            statement=candidate.statement,
            quote=candidate.quote,
            source_id=source.id if source else candidate.source_id,
            source_url=source.url if source else "unbekannt",
            quote_verified=ok,
        )
        (verified if ok else rejected).append(fact)

    for i, fact in enumerate(verified, start=1):
        fact.id = f"F{i}"
    for i, fact in enumerate(rejected, start=1):
        fact.id = f"X{i}"

    return verified + sender_facts(config), rejected

"""Der komplette Ablauf: Quellen -> Recherche -> Schreiben -> Prüfen -> (Überarbeiten -> Prüfen)*

Use-case-neutral: alles Spezifische kommt aus der EngineConfig.
Jeder Lauf wird als JSON unter runs/ gespeichert (Prüfprotokoll).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from core.checker import approved_keys, check, feedback_for
from core.config import EngineConfig
from core.llm import describe
from core.models import RunResult
from core.researcher import research
from core.writer import write
from sources import build_sources

RUNS_DIR = Path(__file__).resolve().parent.parent / "runs"
DEMO_DIR = Path(__file__).resolve().parent.parent / "demo"

Progress = Callable[[str], None]


def run(
    config: EngineConfig,
    inputs: dict[str, str],
    on_progress: Progress | None = None,
    use_cache: bool = True,
) -> RunResult:
    say = on_progress or (lambda _msg: None)
    t0 = time.monotonic()
    result = RunResult(config_name=config.name, inputs=inputs, model=describe())

    say("Quellen werden abgerufen …")
    result.sources = build_sources(config, inputs, use_cache=use_cache)

    say(f"Recherche-Agent liest {len(result.sources)} Quelle(n) …")
    result.facts, result.rejected_facts = research(config, result.sources)

    say("Schreib-Agent erstellt den ersten Entwurf …")
    draft = write(config, result.facts)
    result.drafts.append(draft)

    approved: set = set()
    while True:
        say(f"Prüf-Agent prüft Entwurf {draft.round} ({len(draft.claims)} Sätze) …")
        review = check(config, result.facts, draft, already_approved=approved)
        result.reviews.append(review)
        approved |= approved_keys(draft, review)

        if review.approved:
            say(f"Entwurf {draft.round} freigegeben.")
            break
        if draft.round > config.max_revision_rounds:
            say(f"Nach {config.max_revision_rounds} Überarbeitungen noch Mängel – unbelegte Sätze werden entfernt.")
            break

        say(f"{len(review.rejected)} Satz/Sätze abgelehnt – Schreib-Agent überarbeitet …")
        draft = write(config, result.facts, previous=draft, feedback=feedback_for(draft, review))
        result.drafts.append(draft)

    result.duration_s = time.monotonic() - t0
    save(result)
    return result


def list_runs() -> list[Path]:
    return sorted(RUNS_DIR.glob("*.json"), reverse=True)


def list_demo_runs() -> list[Path]:
    """Kuratierte Läufe für die Präsentation (werden im Gegensatz zu runs/ eingecheckt)."""
    return sorted(DEMO_DIR.glob("*.json"))


def load_run(path: Path) -> RunResult:
    return RunResult.model_validate_json(path.read_text(encoding="utf-8"))


def save(result: RunResult) -> Path:
    RUNS_DIR.mkdir(exist_ok=True)
    stamp = result.started_at.strftime("%Y%m%d-%H%M%S")
    path = RUNS_DIR / f"{stamp}_{result.config_name}.json"
    path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    return path

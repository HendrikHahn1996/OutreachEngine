"""Prüft Schritt 1: Konfigurationen laden, Modelle validieren, optional API-Verbindung.

Aufruf:
    .venv/bin/python scripts/check_setup.py          # ohne API-Aufruf
    .venv/bin/python scripts/check_setup.py --api    # zusätzlich ein Test-Call
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pydantic import BaseModel  # noqa: E402

from core.config import list_configs, load_config  # noqa: E402
from core.models import ClaimCheckOutput, Claim, Draft, DraftOutput, ResearchOutput  # noqa: E402


def check_configs() -> None:
    names = list_configs()
    assert {"sales", "recruiting"} <= set(names), names
    for name in names:
        cfg = load_config(name)
        field_names = {f.name for f in cfg.inputs}
        for ex in cfg.examples:
            assert set(ex.values) == field_names, f"{name}/{ex.name}: Felder {set(ex.values)} != {field_names}"
            for field, value in ex.values.items():
                if value.startswith("examples/"):
                    assert (ROOT / value).is_file(), f"{name}/{ex.name}: fehlt {value}"
        print(f"  ✓ {name:<11} {len(cfg.inputs)} Eingabefeld(er), {len(cfg.sender.facts)} Absender-Fakten, "
              f"{len(cfg.examples)} Beispiel(e)")


def check_models() -> None:
    # Die Output-Schemas müssen sich in JSON-Schema übersetzen lassen (für Structured Outputs).
    for schema in (ResearchOutput, DraftOutput, ClaimCheckOutput):
        schema.model_json_schema()
    draft = Draft(
        round=1,
        subject="Test",
        claims=[
            Claim(text="Hallo Frau Feldmann,", kind="greeting", fact_ids=[]),
            Claim(text="Sie haben 40 Cron-Jobs nach Airflow migriert.", kind="fact_based", fact_ids=["F1"]),
        ],
    )
    assert draft.word_count == 10, draft.word_count
    print("  ✓ Datenmodelle und JSON-Schemas")


class Ping(BaseModel):
    answer: str


def check_api() -> None:
    from core.llm import describe, structured_call

    out = structured_call("Antworte knapp.", "Sag 'ok'.", Ping, effort="low")
    print(f"  ✓ Modell erreichbar ({describe()}): {out.answer!r}")


if __name__ == "__main__":
    print("Konfigurationen:")
    check_configs()
    print("Modelle:")
    check_models()
    if "--api" in sys.argv:
        print("API:")
        check_api()
    print("Setup OK.")

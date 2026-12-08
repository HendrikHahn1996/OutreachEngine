"""Kompletter Ablauf: Recherche -> Schreiben -> Prüfen -> Überarbeiten.

Beispiele:
    .venv/bin/python scripts/run_pipeline.py recruiting --example
    .venv/bin/python scripts/run_pipeline.py recruiting --example frontend
    .venv/bin/python scripts/run_pipeline.py sales --url https://www.sipgate.de
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.config import load_config  # noqa: E402
from core.llm import describe  # noqa: E402
from core.models import STATUS_LABEL  # noqa: E402
from core.pipeline import RUNS_DIR, run  # noqa: E402

ICON = {"supported": "✅", "unsupported": "❌", "generic": "💬", "violation": "⛔"}
KIND_LABEL = {"greeting": "Gruß", "call_to_action": "Call-to-Action"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("config")
    parser.add_argument("--url", help="Firmen-URL (Sales)")
    parser.add_argument("--example", nargs="?", const="", metavar="NAME",
                        help="Beispiel aus der Konfiguration (ohne NAME: das erste)")
    args = parser.parse_args()

    config = load_config(args.config)
    inputs: dict[str, str] = {}
    if args.example is not None:
        inputs.update(config.example(args.example or None).load())
    for field in config.inputs:
        if field.kind == "url" and args.url:
            inputs[field.name] = args.url

    print(f"Modell: {describe()}\n")
    t0 = time.time()
    result = run(config, inputs, on_progress=lambda m: print(f"  [{time.time() - t0:5.0f} s] {m}"))

    print(f"\nFakten: {len(result.facts)} bestätigt, {len(result.rejected_facts)} abgelehnt (Zitat nicht gefunden)")

    for draft, review in zip(result.drafts, result.reviews):
        print(f"\n=== Entwurf {draft.round} – {'freigegeben' if review.approved else 'abgelehnt'} ===")
        for v in review.verdicts:
            c = draft.claims[v.claim_index]
            tag = ", ".join(c.fact_ids) if c.fact_ids else KIND_LABEL.get(c.kind, c.kind)
            print(f"  {ICON[v.status]} ({v.claim_index}) {c.text}  [{tag}]")
            if v.status != "supported":
                print(f"       → {STATUS_LABEL[v.status]}: {v.reason}")
        for issue in review.draft_issues:
            print(f"  ⚠ {issue}")

    final = result.final_draft
    safe = result.safe_claims()
    print("\n" + "=" * 60)
    if result.approved:
        print("ERGEBNIS: Alle Sätze belegt.\n")
    else:
        removed = len(final.claims) - len(safe)
        print(f"ERGEBNIS: {removed} unbelegte(r) Satz/Sätze entfernt (Sicherheitsnetz).\n")
    print(f"Betreff: {final.subject}\n")
    print("\n".join(c.text for c in safe))
    print("=" * 60)
    print(f"\nDauer: {time.time() - t0:.0f} s – Protokoll gespeichert in {RUNS_DIR.name}/")


if __name__ == "__main__":
    main()

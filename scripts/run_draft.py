"""Recherche + Schreiben: zeigt die Fakten und den daraus geschriebenen Entwurf.

Beispiele:
    .venv/bin/python scripts/run_draft.py recruiting --example
    .venv/bin/python scripts/run_draft.py recruiting --example frontend
    .venv/bin/python scripts/run_draft.py sales --url https://www.sipgate.de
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
from core.researcher import research  # noqa: E402
from core.writer import write  # noqa: E402
from sources import build_sources  # noqa: E402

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

    print(f"Modell: {describe()}")
    t0 = time.time()
    sources = build_sources(config, inputs)
    facts, rejected = research(config, sources)
    t1 = time.time()
    print(f"\n1) Recherche: {len(facts)} Fakten, {len(rejected)} abgelehnt ({t1 - t0:.0f} s)")
    for f in facts:
        print(f"  [{f.id}] {f.statement}")

    draft = write(config, facts)
    t2 = time.time()
    print(f"\n2) Entwurf ({draft.word_count} Wörter, {t2 - t1:.0f} s)")
    print(f"\n  Betreff: {draft.subject}\n")
    for i, c in enumerate(draft.claims):
        tag = ", ".join(c.fact_ids) if c.fact_ids else KIND_LABEL.get(c.kind, c.kind)
        print(f"  ({i}) {c.text}\n       ↳ {tag}")

    print("\n  Formale Prüfung:", "keine Mängel" if not draft.lint else "")
    for issue in draft.lint:
        print(f"   ⚠ {issue}")

    print("\n--- Nachricht als Fließtext ---\n")
    print(f"Betreff: {draft.subject}\n")
    print(draft.body)


if __name__ == "__main__":
    main()

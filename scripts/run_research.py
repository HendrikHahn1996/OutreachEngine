"""Führt nur die Recherche aus und zeigt bestätigte und abgelehnte Fakten.

Beispiele:
    .venv/bin/python scripts/run_research.py recruiting --example
    .venv/bin/python scripts/run_research.py recruiting --example frontend
    .venv/bin/python scripts/run_research.py sales --url https://www.example.com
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
from sources import build_sources  # noqa: E402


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

    t0 = time.time()
    sources = build_sources(config, inputs)
    print(f"\nQuellen ({len(sources)}):")
    for s in sources:
        note = " (gekürzt)" if s.truncated else ""
        print(f"  {s.id}  {s.url}  – {len(s.text)} Zeichen{note}")

    print(f"\nRecherche mit {describe()} …")
    facts, rejected = research(config, sources)

    print(f"\nBestätigte Fakten ({len(facts)}):")
    for f in facts:
        print(f"  [{f.id}] {f.statement}")
        if f.origin == "research":
            print(f"        „{f.quote}“  ← {f.source_id}")

    print(f"\nAbgelehnt, Zitat nicht im Quelltext ({len(rejected)}):")
    for f in rejected:
        print(f"  [{f.id}] {f.statement}\n        „{f.quote}“")

    print(f"\nDauer: {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()

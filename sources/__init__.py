"""Quellen-Adapter: machen aus den Eingaben eines Use Cases eine Liste von `Source`-Objekten.

- kind=url  -> Website abrufen (Startseite + einige relevante Unterseiten)
- kind=text -> eingefügter Text wird direkt zur Quelle
"""

from __future__ import annotations

from core.config import EngineConfig
from core.models import Source

from .text import text_source
from .web import fetch_site


def build_sources(config: EngineConfig, inputs: dict[str, str], use_cache: bool = True) -> list[Source]:
    sources: list[Source] = []
    for field in config.inputs:
        value = (inputs.get(field.name) or "").strip()
        if not value:
            raise ValueError(f"Eingabe '{field.label}' fehlt.")
        if field.kind == "url":
            sources.extend(fetch_site(value, start_index=len(sources) + 1, use_cache=use_cache))
        else:
            sources.append(text_source(field.name, field.label, value, index=len(sources) + 1))
    return sources

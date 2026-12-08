"""Eingefügter Text (Stellenbeschreibung, Profil) als Quelle."""

from __future__ import annotations

from core.models import Source


def text_source(name: str, label: str, text: str, index: int) -> Source:
    return Source(id=f"Q{index}", url=f"input:{name}", title=label, text=text.strip())

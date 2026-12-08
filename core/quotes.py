"""Deterministische Zitat-Prüfung – ohne Sprachmodell.

Ein Fakt gilt nur dann als belegt, wenn sein Zitat tatsächlich im Quelltext steht.
Erfundene oder "geglättete" Zitate fallen hier heraus, egal welches Modell sie erzeugt hat.

Toleriert werden nur rein typografische Unterschiede:
Groß-/Kleinschreibung, Leerzeichen/Zeilenumbrüche, Anführungszeichen- und Strichvarianten,
Markdown-Zeichen, Doppelpunkt/Semikolon sowie Auslassungen mit "..." (jeder Teil muss in
Reihenfolge vorkommen).
"""

from __future__ import annotations

import re
import unicodedata

_QUOTES = str.maketrans({"„": '"', "“": '"', "”": '"', "«": '"', "»": '"', "‚": "'", "‘": "'", "’": "'"})
_DASHES = re.compile(r"[‐‑‒–—−]")
# Markdown-Zeichen sowie Doppelpunkt/Semikolon (Überschrift "## Skills" wird im Zitat oft zu "Skills:")
_MARKDOWN = re.compile(r"[*_#`>|:;]")
_SPACE = re.compile(r"\s+")
_ELLIPSIS = re.compile(r"\s*(?:\.\.\.|…|\[\.\.\.\])\s*")

MIN_QUOTE_CHARS = 8


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_QUOTES)
    text = _DASHES.sub("-", text)
    text = _MARKDOWN.sub(" ", text)
    return _SPACE.sub(" ", text).strip().lower()


def quote_in_text(quote: str, text: str) -> bool:
    haystack = normalize(text)
    parts = [normalize(p).strip(" .,;:\"'") for p in _ELLIPSIS.split(quote)]
    parts = [p for p in parts if p]
    if not parts or sum(len(p) for p in parts) < MIN_QUOTE_CHARS:
        return False
    pos = 0
    for part in parts:
        found = haystack.find(part, pos)
        if found == -1:
            return False
        pos = found + len(part)
    return True

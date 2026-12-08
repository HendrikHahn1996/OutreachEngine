"""Laden und Validieren der Use-Case-Konfigurationen (configs/*.yaml).

Der Kern kennt weder "Sales" noch "Recruiting". Alles, was einen Anwendungsfall
ausmacht – Eingabefelder, Ziel, Ton, Absender-Fakten, Verbote – steht in YAML.
Ein neuer Anwendungsfall = eine neue YAML-Datei, kein neuer Code.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

CONFIG_DIR = Path(__file__).resolve().parent.parent / "configs"


class InputField(BaseModel):
    """Ein Eingabefeld; die Oberfläche wird daraus generiert."""

    name: str
    label: str
    kind: Literal["url", "text"]
    help: str = ""
    example_file: str | None = Field(
        default=None, description="Pfad (relativ zum Projekt) zu einer Beispieldatei für die Demo"
    )


class SenderFact(BaseModel):
    """Fakten über den Absender. Sie gelten als belegt (Quelle: Konfiguration)."""

    statement: str


class Sender(BaseModel):
    name: str
    role: str
    organization: str
    facts: list[SenderFact] = []


class EngineConfig(BaseModel):
    name: str
    label: str
    description: str
    inputs: list[InputField]

    sender: Sender
    recipient: str = Field(description="Wer die Nachricht bekommt, z. B. 'Head of Data der Zielfirma'")
    goal: str
    tone: str
    language: Literal["de", "en"] = "de"
    max_words: int = 120

    fact_focus: list[str] = Field(description="Worauf der Recherche-Agent achten soll")
    min_facts: int = Field(default=3, description="Mindestzahl Fakten je Quelle")
    max_facts: int = Field(default=12, description="Höchstzahl Fakten je Quelle")
    forbidden: list[str] = Field(default=[], description="Aussagen, die der Prüf-Agent immer ablehnt")
    structure: list[str] = Field(
        default=[], description="Gliederung der Nachricht, Abschnitt für Abschnitt (leer = Standardaufbau)"
    )
    max_revision_rounds: int = 2

    def source_label(self, url: str) -> str:
        """Lesbare Herkunft einer Quelle, z. B. 'Stellenbeschreibung' statt 'input:job_description'."""
        if url.startswith("config:"):
            return "Absender"
        if url.startswith("input:"):
            name = url.removeprefix("input:")
            return next((f.label for f in self.inputs if f.name == name), name)
        return url


def list_configs() -> list[str]:
    return sorted(p.stem for p in CONFIG_DIR.glob("*.yaml"))


def load_config(name: str) -> EngineConfig:
    path = CONFIG_DIR / f"{name}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Keine Konfiguration '{name}' in {CONFIG_DIR} (vorhanden: {list_configs()})")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return EngineConfig.model_validate(data)

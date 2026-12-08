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

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "configs"


class InputField(BaseModel):
    """Ein Eingabefeld; die Oberfläche wird daraus generiert."""

    name: str
    label: str
    kind: Literal["url", "text"]
    help: str = ""


class ExampleSet(BaseModel):
    """Ein benanntes Beispiel: Werte für die Eingabefelder (Text oder Pfad zu einer Datei)."""

    name: str = Field(description="Kurzname für die Kommandozeile, z. B. 'frontend'")
    label: str = Field(description="Anzeige in der Oberfläche")
    values: dict[str, str] = Field(description="Feldname -> Pfad (relativ zum Projekt) oder direkter Wert, z. B. eine URL")

    def load(self) -> dict[str, str]:
        out = {}
        for field, value in self.values.items():
            path = ROOT / value
            out[field] = path.read_text(encoding="utf-8") if path.is_file() else value
        return out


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
    examples: list[ExampleSet] = Field(default=[], description="Beispiel-Eingaben für Demo und Tests")

    def example(self, name: str | None = None) -> ExampleSet:
        """Beispiel nach Name; ohne Name das erste."""
        if not self.examples:
            raise ValueError(f"Konfiguration '{self.name}' hat keine Beispiele.")
        if not name:
            return self.examples[0]
        for ex in self.examples:
            if ex.name == name:
                return ex
        raise ValueError(f"Beispiel '{name}' unbekannt (vorhanden: {', '.join(e.name for e in self.examples)})")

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


# ---------------------------------------------------------------------------
# Profil: eigene Werte für Absender und Nachricht, ohne die YAML in configs/ zu ändern.
# Liegt in profiles/<name>.yaml (nicht eingecheckt) und überschreibt nur diese Felder.
# ---------------------------------------------------------------------------

PROFILE_DIR = ROOT / "profiles"
PROFILE_FIELDS = ("sender", "recipient", "goal", "tone", "language", "max_words")


def profile_path(name: str) -> Path:
    return PROFILE_DIR / f"{name}.yaml"


def has_profile(name: str) -> bool:
    return profile_path(name).is_file()


def profile_of(config: EngineConfig) -> dict:
    """Die Profil-Felder einer Konfiguration als einfaches dict (für Formular und Speichern)."""
    return config.model_dump(include=set(PROFILE_FIELDS))


def save_profile(name: str, profile: dict) -> EngineConfig:
    """Prüft das Profil gegen die Konfiguration und speichert es. Gibt die neue Konfiguration zurück."""
    profile = {k: v for k, v in profile.items() if k in PROFILE_FIELDS}
    config = EngineConfig.model_validate({**_load_base(name), **profile})  # wirft bei ungültigen Werten
    PROFILE_DIR.mkdir(exist_ok=True)
    profile_path(name).write_text(
        yaml.safe_dump(profile_of(config), allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    return config


def reset_profile(name: str) -> None:
    profile_path(name).unlink(missing_ok=True)


def _load_base(name: str) -> dict:
    path = CONFIG_DIR / f"{name}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Keine Konfiguration '{name}' in {CONFIG_DIR} (vorhanden: {list_configs()})")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_config(name: str, *, use_profile: bool = True) -> EngineConfig:
    """Lädt configs/<name>.yaml; ein gespeichertes Profil überschreibt Absender und Nachrichtenwerte."""
    data = _load_base(name)
    if use_profile and has_profile(name):
        profile = yaml.safe_load(profile_path(name).read_text(encoding="utf-8")) or {}
        data.update({k: v for k, v in profile.items() if k in PROFILE_FIELDS})
    return EngineConfig.model_validate(data)

"""Dünne Hülle um das Sprachmodell: ein Aufruf, ein validiertes Pydantic-Objekt zurück.

Alle Agenten nutzen nur `structured_call`. Welcher Anbieter dahinter steckt,
entscheidet die Umgebungsvariable LLM_PROVIDER:

    LLM_PROVIDER=ollama      lokal und kostenlos (Standard)
    LLM_PROVIDER=anthropic   Claude über die Anthropic API

Beide liefern über ein JSON-Schema garantiert strukturierte Antworten.
"""

from __future__ import annotations

import os
from typing import Any, TypeVar

import httpx
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

load_dotenv()

PROVIDER = os.getenv("LLM_PROVIDER", "ollama").lower()

ANTHROPIC_MODEL = os.getenv("OUTREACH_MODEL", "claude-opus-5-5")
ANTHROPIC_EFFORT = os.getenv("OUTREACH_EFFORT", "medium")

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:14b")
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "32768"))

MODEL = OLLAMA_MODEL if PROVIDER == "ollama" else ANTHROPIC_MODEL

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    pass


def structured_call(system: str, user: str, schema: type[T], *, effort: str | None = None) -> T:
    """Schickt einen Prompt und erzwingt eine Antwort im Format `schema`."""
    if PROVIDER == "ollama":
        return _ollama_call(system, user, schema)
    if PROVIDER == "anthropic":
        return _anthropic_call(system, user, schema, effort)
    raise LLMError(f"Unbekannter LLM_PROVIDER '{PROVIDER}' (erlaubt: ollama, anthropic)")


def describe() -> str:
    return f"{PROVIDER}:{MODEL}"


# ---------------------------------------------------------------------------
# Ollama (lokal)
# ---------------------------------------------------------------------------


def _inline_refs(schema: dict[str, Any]) -> dict[str, Any]:
    """Ersetzt $ref/$defs durch die Definitionen selbst – robuster für Ollamas Grammatik."""
    defs = schema.get("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return resolve(defs[node["$ref"].split("/")[-1]])
            return {k: resolve(v) for k, v in node.items() if k != "$defs"}
        if isinstance(node, list):
            return [resolve(x) for x in node]
        return node

    return resolve(schema)


def _ollama_call(system: str, user: str, schema: type[T]) -> T:
    payload = {
        "model": OLLAMA_MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "format": _inline_refs(schema.model_json_schema()),
        "stream": False,
        # Ohne num_ctx schneidet Ollama lange Prompts stillschweigend ab.
        "options": {"temperature": 0, "num_ctx": OLLAMA_NUM_CTX},
    }
    try:
        resp = httpx.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=600)
    except httpx.ConnectError as e:
        raise LLMError(f"Ollama nicht erreichbar unter {OLLAMA_URL} – läuft `ollama serve`?") from e
    except httpx.TimeoutException as e:
        raise LLMError("Ollama hat nicht rechtzeitig geantwortet.") from e
    if resp.status_code == 404:
        raise LLMError(f"Modell '{OLLAMA_MODEL}' fehlt – `ollama pull {OLLAMA_MODEL}` ausführen.")
    if resp.status_code != 200:
        raise LLMError(f"Ollama-Fehler {resp.status_code}: {resp.text[:300]}")

    data = resp.json()
    if data.get("done_reason") == "length":
        raise LLMError("Antwort wurde abgeschnitten (Kontext oder Ausgabelänge zu klein).")
    try:
        return schema.model_validate_json(data["message"]["content"])
    except ValidationError as e:
        raise LLMError(f"Antwort passt nicht zum Schema {schema.__name__}: {e}") from e


# ---------------------------------------------------------------------------
# Anthropic (Claude)
# ---------------------------------------------------------------------------


def _anthropic_call(system: str, user: str, schema: type[T], effort: str | None) -> T:
    import anthropic

    client = anthropic.Anthropic()  # liest ANTHROPIC_API_KEY bzw. `ant auth login`
    try:
        response = client.beta.messages.parse(
            model=ANTHROPIC_MODEL,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_format=schema,
            output_config={"effort": effort or ANTHROPIC_EFFORT},
            # Lehnt das Modell ab, springt serverseitig ein Ersatzmodell ein.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError as e:
        raise LLMError("API-Key fehlt oder ist ungültig (ANTHROPIC_API_KEY in .env setzen).") from e
    except anthropic.RateLimitError as e:
        raise LLMError("Rate-Limit erreicht, bitte kurz warten.") from e
    except anthropic.APIStatusError as e:
        raise LLMError(f"API-Fehler {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise LLMError("Keine Verbindung zur Anthropic API.") from e

    if response.stop_reason == "refusal":
        raise LLMError("Das Modell hat die Anfrage abgelehnt.")
    if response.stop_reason == "max_tokens":
        raise LLMError("Antwort wurde abgeschnitten (max_tokens erreicht).")
    if response.parsed_output is None:
        raise LLMError("Antwort ließ sich nicht in das erwartete Schema parsen.")
    return response.parsed_output

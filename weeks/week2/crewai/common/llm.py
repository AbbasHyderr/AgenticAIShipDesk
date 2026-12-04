"""OpenRouter LLM helper for CrewAI (LiteLLM `openrouter/...` models)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

for _parent in Path(__file__).resolve().parents:
    if (_parent / "weeks").is_dir() and (_parent / ".env.example").is_file():
        load_dotenv(_parent / ".env")
        break

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


def openrouter_api_key() -> str | None:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key or key.strip() in {"", "your-openrouter-api-key-here"}:
        return None
    return key.strip()


def openrouter_model_name() -> str:
    return (
        os.environ.get("OPENROUTER_MODEL", "openrouter/free").strip()
        or "openrouter/free"
    )


def make_llm():
    from crewai import LLM

    key = openrouter_api_key()
    if not key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is required for live CrewAI runs. "
            "Set it in the track-root .env (copy from .env.example). "
            "Use --offline for fixture heuristics without an LLM."
        )
    # LiteLLM OpenRouter provider: openrouter/<openrouter-model-id>
    return LLM(
        model=f"openrouter/{openrouter_model_name()}",
        api_key=key,
        base_url=OPENROUTER_BASE_URL,
        temperature=0.2,
    )

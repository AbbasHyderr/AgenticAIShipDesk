"""Prompt-cache controls + pre-warm for OpenRouter / Anthropic-compatible APIs.

OpenRouter track note: not every model honors Anthropic `cache_control` or
OpenAI prompt-cache discounts. We always mark the stable system+tools prefix,
attempt a pre-warm (`max_tokens=0`), and record usage so before/after can be
measured even when the provider only returns standard token counts.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any

from openai import APIStatusError, OpenAI

from .tools_bridge import openai_tools

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

SYSTEM_PROMPT = (
    "You are a multi-carrier shipment exception triage agent. "
    "Use get_shipment_history and check_customs_calendar as needed, then call "
    "submit_triage_result exactly once. Recommend only — never take action. "
    "Prefer notify_customer for known holiday customs holds; escalate cold-chain "
    "breaches; use recommend_reroute only when a missed connection cannot recover."
)

# Stable across every request in a triage session — cache this, not the event.
STABLE_PREFIX_CHARS = len(SYSTEM_PROMPT) + sum(
    len(str(t)) for t in openai_tools(include_submit=True)
)


@dataclass
class CacheStats:
    prewarm_ok: bool = False
    prewarm_error: str | None = None
    prewarm_latency_ms: float | None = None
    cache_control_attached: bool = False
    provider_note: str = (
        "OpenRouter: cache hits depend on upstream model support; "
        "we always send a stable system+tools prefix and log usage."
    )
    usage: dict[str, Any] = field(default_factory=dict)


_last_stats = CacheStats()


def get_cache_stats() -> CacheStats:
    return _last_stats


def _api_key() -> str | None:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key or key.strip() in {"", "your-openrouter-api-key-here"}:
        return None
    return key.strip()


def make_client() -> OpenAI | None:
    key = _api_key()
    if not key:
        return None
    return OpenAI(
        api_key=key,
        base_url=OPENROUTER_BASE_URL,
        timeout=25.0,
        max_retries=0,
        default_headers={
            "HTTP-Referer": "https://github.com/ai-agent-track/week4-deploy",
            "X-Title": "Week4 Deploy",
        },
    )


def cached_system_message(*, use_anthropic_cache_control: bool = True) -> dict[str, Any]:
    """Mark the stable system prompt as cacheable when the wire format allows it."""
    if use_anthropic_cache_control:
        return {
            "role": "system",
            "content": [
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
        }
    return {"role": "system", "content": SYSTEM_PROMPT}


def build_messages(event: dict[str, Any], *, attach_cache_control: bool = True) -> list[dict]:
    user = (
        f"Triage this exception event: {event}. "
        "Use tools as needed, then submit_triage_result exactly once."
    )
    return [
        cached_system_message(use_anthropic_cache_control=attach_cache_control),
        {"role": "user", "content": user},
    ]


def tools_with_optional_cache() -> list[dict]:
    """Return OpenAI-style tools; Anthropic-style cache on last tool when remapped later."""
    return openai_tools(include_submit=True)


def prewarm(model: str | None = None) -> CacheStats:
    """Load stable system+tools into provider cache before real traffic.

    Uses max_tokens=0 when the API accepts it; otherwise a 1-token no-op.
    """
    global _last_stats
    stats = CacheStats(cache_control_attached=True)
    client = make_client()
    if client is None:
        stats.prewarm_error = "OPENROUTER_API_KEY not set — prewarm skipped"
        _last_stats = stats
        return stats

    model_id = (
        model
        or os.environ.get("OPENROUTER_MODEL_CHEAP")
        or os.environ.get("OPENROUTER_MODEL")
        or "openrouter/free"
    )
    messages = [
        cached_system_message(use_anthropic_cache_control=True),
        {"role": "user", "content": "prewarm"},
    ]
    tools = tools_with_optional_cache()
    started = time.perf_counter()
    try:
        try:
            resp = client.chat.completions.create(
                model=model_id,
                messages=messages,
                tools=tools,
                max_tokens=0,
            )
        except APIStatusError:
            resp = client.chat.completions.create(
                model=model_id,
                messages=messages,
                tools=tools,
                max_tokens=1,
            )
        stats.prewarm_ok = True
        usage = getattr(resp, "usage", None)
        if usage is not None:
            stats.usage = (
                usage.model_dump() if hasattr(usage, "model_dump") else dict(usage)
            )
    except Exception as exc:  # noqa: BLE001
        stats.prewarm_ok = False
        stats.prewarm_error = f"{type(exc).__name__}: {exc}"
    stats.prewarm_latency_ms = (time.perf_counter() - started) * 1000.0
    _last_stats = stats
    return stats


def estimate_uncached_input_tokens() -> int:
    """Rough stand-in when provider does not expose cache-read tokens."""
    # ~4 chars/token heuristic for the stable prefix
    return max(1, STABLE_PREFIX_CHARS // 4)

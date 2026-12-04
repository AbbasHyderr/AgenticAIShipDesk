"""Raw ReAct loop for shipment-exception triage. No agent framework.

Uses OpenRouter (OpenAI-compatible chat completions) via OPENROUTER_API_KEY in .env.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import APIStatusError, OpenAI

from tools import DISPATCH, openai_tools

# Track-root .env (shared across weeks).
for _parent in Path(__file__).resolve().parents:
    if (_parent / "weeks").is_dir() and (_parent / ".env.example").is_file():
        load_dotenv(_parent / ".env")
        break

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
MODEL = (
    os.environ.get("OPENROUTER_MODEL", "openrouter/free").strip() or "openrouter/free"
)
NEEDS_HUMAN_REVIEW = "needs_human_review"

SYSTEM = """You are a shipment-exception triage assistant. Given an exception
event, use the available tools to gather context, then produce a triage
recommendation. Do not take action yourself — only recommend."""

SAMPLES = {
    "customs": (
        "Triage this exception event: shipment_id SHIP-HE-001, carrier dhl, "
        "event_code HE, location_country CN, occurred_at 2026-02-17T09:30:00Z. "
        "Use the tools before you recommend."
    ),
    "cold_chain": (
        "Triage this exception event: shipment_id SHIP-CC-002, carrier maersk, "
        "event_code XL, location_country NL, occurred_at 2026-03-04T11:15:00Z. "
        "The event is a cold-chain temperature excursion. Use the tools before you recommend."
    ),
    "missed_scan": (
        "Triage this exception event: shipment_id SHIP-XL-003, carrier regional_ground, "
        "event_code XL, location_country US, occurred_at 2026-04-09T18:00:00Z. "
        "The event is a missed scan past SLA. Use the tools before you recommend."
    ),
    "missing": (
        "Triage this exception event: shipment_id SHIP-MISSING, carrier dhl, "
        "event_code HE, location_country US, occurred_at 2026-01-01T00:00:00Z. "
        "Use the tools before you recommend."
    ),
}


def _api_key() -> str:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key or key.strip() in {"", "your-openrouter-api-key-here"}:
        raise RuntimeError(
            "Set OPENROUTER_API_KEY in the track-root .env "
            "(copy from .env.example). Get a key at https://openrouter.ai/keys"
        )
    return key.strip()


def make_client() -> OpenAI:
    return OpenAI(
        api_key=_api_key(),
        base_url=OPENROUTER_BASE_URL,
        default_headers={
            "HTTP-Referer": "https://github.com/ai-agent-track/week1-raw-loop",
            "X-Title": "Week1 Raw Loop",
        },
    )


def _execute_tool(name: str, tool_input: dict) -> dict:
    fn = DISPATCH.get(name)
    if fn is None:
        return {"error": "unknown_tool", "name": name}
    try:
        return fn(**(tool_input or {}))
    except Exception as exc:
        return {"error": type(exc).__name__, "message": str(exc)}


def _parse_tool_args(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {"error": "invalid_json_arguments", "raw": raw}
    return parsed if isinstance(parsed, dict) else {"value": parsed}


def _message_dict(message) -> dict:
    """Normalize an SDK message into a plain chat-completions dict."""
    tool_calls = getattr(message, "tool_calls", None) or []
    payload: dict = {
        "role": message.role,
        "content": message.content,
    }
    if tool_calls:
        payload["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.function.name,
                    "arguments": tc.function.arguments or "{}",
                },
            }
            for tc in tool_calls
        ]
    return payload


def _generate(client: OpenAI, *, messages: list[dict], tools: list[dict], retries: int = 4):
    """Chat completions with short backoff on transient 429/503."""
    delay = 2.0
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            return client.chat.completions.create(
                model=MODEL,
                messages=messages,
                tools=tools,
                tool_choice="auto",
                max_tokens=1024,
            )
        except APIStatusError as exc:
            last_exc = exc
            if exc.status_code not in {429, 503} or attempt == retries - 1:
                raise
            time.sleep(delay)
            delay = min(delay * 2, 20.0)
    assert last_exc is not None
    raise last_exc


def run_agent(user_message: str, max_turns: int = 8, *, client=None) -> str:
    """Run the tool loop. Returns the model's text, or needs_human_review at the turn cap.

    Pass client only to drive the loop without the network. A real run constructs
    an OpenAI client pointed at OpenRouter from OPENROUTER_API_KEY.
    """
    if client is None:
        client = make_client()

    tools = openai_tools()
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": user_message},
    ]

    for _turn in range(max_turns):
        response = _generate(client, messages=messages, tools=tools)
        choice = response.choices[0] if response.choices else None
        if choice is None or choice.message is None:
            return NEEDS_HUMAN_REVIEW

        message = choice.message
        messages.append(_message_dict(message))

        tool_calls = list(message.tool_calls or [])
        if not tool_calls:
            text = (message.content or "").strip()
            return text or NEEDS_HUMAN_REVIEW

        for tc in tool_calls:
            args = _parse_tool_args(tc.function.arguments)
            payload = _execute_tool(tc.function.name, args)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(payload),
                }
            )

    return NEEDS_HUMAN_REVIEW


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] in {"-h", "--help"}:
        names = ", ".join(SAMPLES)
        print(f"Usage: py -3 agent.py <{names}>")
        print("       py -3 agent.py <freeform exception text>")
        print(
            "Requires OPENROUTER_API_KEY in .env. "
            "The agent only recommends; it does not act."
        )
        raise SystemExit(0 if len(sys.argv) > 1 else 1)

    if len(sys.argv) == 2 and sys.argv[1] in SAMPLES:
        message = SAMPLES[sys.argv[1]]
    else:
        message = " ".join(sys.argv[1:])
    print(run_agent(message))


if __name__ == "__main__":
    main()

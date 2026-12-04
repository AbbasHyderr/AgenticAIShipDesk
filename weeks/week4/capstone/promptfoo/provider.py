"""Custom promptfoo Python provider — offline or live OpenRouter triage."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.triage.runner import resolve_mode, run_triage  # noqa: E402


def _file_uri_to_path(uri: str) -> Path:
    path = uri[7:] if uri.startswith("file://") else uri
    # file:///C:/... → C:/...
    if path.startswith("/") and len(path) > 2 and path[2] == ":":
        path = path[1:]
    p = Path(path)
    if not p.is_file():
        p = HERE / path
    return p


def _coerce_payload(raw: Any, context: dict | None) -> Any:
    """Resolve promptfoo vars; load file:// when promptfoo leaves the URI literal."""
    if context and isinstance(context.get("vars"), dict):
        var = context["vars"].get("event_json")
        if var is not None:
            raw = var

    if isinstance(raw, (dict, list)):
        return raw

    if not isinstance(raw, str):
        raise TypeError(f"expected JSON string or object, got {type(raw).__name__}")

    text = raw.strip()
    if text.startswith("file://"):
        text = _file_uri_to_path(text).read_text(encoding="utf-8")

    return json.loads(text)


def call_api(prompt: str, options: dict | None = None, context: dict | None = None):
    """promptfoo python provider entrypoint."""
    del options
    try:
        data = _coerce_payload(prompt, context)
    except (json.JSONDecodeError, OSError, TypeError) as exc:
        return {
            "output": json.dumps(
                {"error": "invalid_json", "raw": str(prompt)[:500], "detail": str(exc)}
            )
        }

    event = data["event"] if isinstance(data, dict) and "event" in data else data
    # Prefer explicit env; otherwise offline so promptfoo stays deterministic unless asked.
    mode_env = (os.environ.get("WEEK3_TRIAGE_MODE") or "offline").lower()
    mode = resolve_mode(mode_env if mode_env else "offline")
    run = run_triage(event, mode=mode)
    return {
        "output": run.result.model_dump_json(),
        "metadata": {"mode": run.mode, "tools": run.tool_names(), "flags": run.flags},
    }

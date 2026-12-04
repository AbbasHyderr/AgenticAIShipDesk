"""Quick live OpenRouter triage against one golden case (or raw event JSON).

Examples:
  py -3 run_live.py --case customs_hold_false_positive
  py -3 run_live.py --case genuine_cold_chain_breach
  py -3 run_evals.py --live --case customs_hold_false_positive
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from triage.live_openrouter import openrouter_api_key, openrouter_model
from triage.runner import run_triage


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Live OpenRouter Week 3 triage")
    parser.add_argument(
        "--case",
        default="customs_hold_false_positive",
        help="Golden case id under promptfoo/golden_cases/",
    )
    parser.add_argument(
        "--event-json",
        help="Optional path to a raw event JSON (overrides --case)",
    )
    args = parser.parse_args(argv)

    if openrouter_api_key() is None:
        print(
            "OPENROUTER_API_KEY missing. Set it in the track-root .env "
            "(copy from .env.example).",
            file=sys.stderr,
        )
        return 1

    if args.event_json:
        data = json.loads(Path(args.event_json).read_text(encoding="utf-8"))
        event = data["event"] if "event" in data and "shipment_id" not in data else data
    else:
        path = ROOT / "promptfoo" / "golden_cases" / f"{args.case}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        event = data["event"]

    print(f"model={openrouter_model()}")
    run = run_triage(event, mode="live")
    print(f"mode={run.mode}")
    print(f"tools={run.tool_names()}")
    print(f"flags={run.flags}")
    print(run.result.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

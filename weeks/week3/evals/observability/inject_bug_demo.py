"""Observability exercise: inject a 3-hop bug, explain it from the trace alone.

Bug: regional/dhl specialist calls check_customs_calendar with country_code=XX
instead of the event's real location_country (e.g. CN). That makes a Lunar New
Year false-positive look like a genuine customs hold.

Run:
  py -3 -m observability.inject_bug_demo
  # compare with:
  py -3 -m observability.traced_pipeline --case customs_hold_false_positive
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from observability.instrumentation import setup_tracing
from observability.traced_pipeline import run_traced_triage


def main() -> int:
    setup_tracing(force_console=True)
    case = json.loads(
        (ROOT / "promptfoo" / "golden_cases" / "customs_hold_false_positive.json")
        .read_text(encoding="utf-8")
    )
    event = case["event"]

    # Deterministic offline comparison for the exercise; use --live via
    # traced_pipeline for OpenRouter traces.
    print("=== CLEAN RUN (offline) ===")
    clean, tid_clean = run_traced_triage(
        event, inject_wrong_country=False, mode="offline"
    )
    print(f"trace_id={tid_clean}")
    print(
        f"action={clean.result.recommended_action} "
        f"false_positive={clean.result.is_false_positive}"
    )

    print("\n=== BUG INJECTED (wrong country on calendar, offline) ===")
    buggy, tid_bug = run_traced_triage(
        event, inject_wrong_country=True, mode="offline"
    )
    print(f"trace_id={tid_bug}")
    print(
        f"action={buggy.result.recommended_action} "
        f"false_positive={buggy.result.is_false_positive}"
    )
    print(f"flags={buggy.flags}")

    print(
        "\nRoot-cause checklist (use spans only):\n"
        "1. agent.supervisor — exception.carrier / shipment_id\n"
        "2. agent.carrier.* — which specialist ran\n"
        "3. execute_tool name=check_customs_calendar — gen_ai.tool.call.arguments\n"
        "   If country_code is XX (or not CN) while the event location is CN,\n"
        "   the calendar miss is explained without opening source.\n"
        f"4. Same-run correlation: clean={tid_clean} buggy={tid_bug}\n"
    )

    # Sanity: bug should change the false-positive classification for this case.
    if clean.result.is_false_positive and not buggy.result.is_false_positive:
        print("Exercise OK: bug flipped false_positive True → False.")
        return 0
    print(
        "Note: outcomes did not diverge as expected; inspect console spans anyway."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

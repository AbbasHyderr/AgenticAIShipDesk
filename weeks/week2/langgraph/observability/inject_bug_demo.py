"""Deliberately wrong country code on regional agent — debug from the trace alone.

  set WEEK2_OFFLINE=1
  py -3 -m observability.inject_bug_demo
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT))

os.environ.setdefault("WEEK2_OFFLINE", "1")
os.environ.setdefault("OTEL_CONSOLE", "1")

from graph.carrier_agents import _execute_tool  # noqa: E402
from observability.instrumentation import format_trace_id, get_tracer, setup_tracing  # noqa: E402


def main() -> int:
    setup_tracing(service_name="week2-inject-bug-demo")
    tracer = get_tracer("inject-bug-demo")
    with tracer.start_as_current_span("agent.supervisor") as root:
        root.set_attribute("gen_ai.agent.name", "carrier-router")
        with tracer.start_as_current_span("agent.carrier.regional") as agent:
            agent.set_attribute("gen_ai.agent.name", "regional-specialist")
            # BUG: wrong country for a US shipment — visible in gen_ai.tool.call.arguments
            _execute_tool(
                "check_customs_calendar",
                {"country_code": "XX", "date": "2026-04-09"},
            )
            _execute_tool(
                "get_shipment_history",
                {"shipment_id": "SHIP-XL-003"},
            )
        trace_id = format_trace_id(root)
    print(json.dumps({"trace_id": trace_id, "bug": "country_code=XX"}, indent=2))
    print("Inspect the console/Langfuse spans: execute_tool arguments show XX.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

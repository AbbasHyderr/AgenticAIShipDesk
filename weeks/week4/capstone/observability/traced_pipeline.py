"""Multi-hop traced triage: supervisor → carrier → tools → LLM decision.

One shared trace_id across hops so a wrong calendar country (or similar) is
debuggable from the span tree alone.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.triage.live_openrouter import openrouter_model
from app.triage.runner import TriageRun, resolve_mode, run_triage
from app.triage.tools_bridge import dump_json, redact_pii

from .instrumentation import get_tracer


def run_traced_triage(
    event: dict,
    *,
    inject_wrong_country: bool = False,
    mode: str | None = None,
    prefetched: dict[str, dict] | None = None,
) -> tuple[TriageRun, str]:
    """Return (TriageRun, trace_id_hex)."""
    tracer = get_tracer()
    resolved = resolve_mode(mode)

    with tracer.start_as_current_span("agent.supervisor") as root:
        root.set_attribute("gen_ai.agent.id", "supervisor")
        root.set_attribute("gen_ai.agent.name", "supervisor")
        root.set_attribute("gen_ai.agent.version", "week3-1")
        root.set_attribute("exception.shipment_id", event.get("shipment_id", ""))
        root.set_attribute("exception.carrier", event.get("carrier", ""))
        root.set_attribute("triage.mode", resolved)

        carrier = event["carrier"]
        node = {"dhl": "dhl", "maersk": "maersk", "regional_ground": "regional"}[
            carrier
        ]
        root.set_attribute("routing.next_node", node)

        with tracer.start_as_current_span(f"agent.carrier.{node}") as agent_span:
            agent_span.set_attribute("gen_ai.agent.id", node)
            agent_span.set_attribute("gen_ai.agent.name", f"{carrier}_specialist")
            agent_span.set_attribute("gen_ai.agent.version", "week3-1")

            def on_tool(name: str, args: dict, result: dict) -> None:
                with tracer.start_as_current_span("execute_tool") as tool_span:
                    tool_span.set_attribute("gen_ai.tool.name", name)
                    tool_span.set_attribute(
                        "gen_ai.tool.call.arguments",
                        dump_json(redact_pii(args)),
                    )
                    tool_span.set_attribute(
                        "gen_ai.tool.call.result",
                        dump_json(redact_pii(result)),
                    )

            llm_meta: dict[str, Any] = {
                "model": (
                    openrouter_model() if resolved == "live" else "offline-heuristic"
                ),
                "input_tokens": 0,
                "output_tokens": 0,
                "finish_reason": "stop",
            }

            def on_llm(info: dict[str, Any]) -> None:
                llm_meta.update(info)

            with tracer.start_as_current_span("gen_ai.chat") as llm_span:
                run = run_triage(
                    event,
                    mode=resolved,
                    inject_wrong_country=inject_wrong_country,
                    on_tool=on_tool,
                    on_llm=on_llm if resolved == "live" else None,
                    prefetched=prefetched,
                )
                llm_span.set_attribute("gen_ai.request.model", str(llm_meta["model"]))
                llm_span.set_attribute(
                    "gen_ai.usage.input_tokens", int(llm_meta.get("input_tokens") or 0)
                )
                llm_span.set_attribute(
                    "gen_ai.usage.output_tokens",
                    int(llm_meta.get("output_tokens") or 0),
                )
                llm_span.set_attribute(
                    "gen_ai.response.finish_reasons",
                    str(llm_meta.get("finish_reason") or "stop"),
                )

            agent_span.set_attribute(
                "triage.recommended_action",
                run.result.recommended_action,
            )
            agent_span.set_attribute(
                "triage.is_false_positive",
                run.result.is_false_positive,
            )
            if run.flags:
                agent_span.set_attribute("triage.flags", dump_json(run.flags))

        ctx = root.get_span_context()
        trace_id = format(ctx.trace_id, "032x")
        root.set_attribute("triage.result_json", run.result.model_dump_json())
        return run, trace_id


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run a traced triage demo")
    parser.add_argument(
        "--case",
        default="customs_hold_false_positive",
        help="Golden case id (default: customs_hold_false_positive)",
    )
    parser.add_argument(
        "--inject-bug",
        action="store_true",
        help="Call customs calendar with the wrong country code",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--live",
        action="store_true",
        help="Force live OpenRouter (requires OPENROUTER_API_KEY)",
    )
    mode.add_argument(
        "--offline",
        action="store_true",
        help="Force offline heuristics",
    )
    args = parser.parse_args(argv)

    from .instrumentation import setup_tracing

    setup_tracing()

    if args.live:
        resolved = "live"
    elif args.offline:
        resolved = "offline"
    else:
        resolved = resolve_mode(None)

    case_path = ROOT / "promptfoo" / "golden_cases" / f"{args.case}.json"
    data = json.loads(case_path.read_text(encoding="utf-8"))
    run, trace_id = run_traced_triage(
        data["event"],
        inject_wrong_country=args.inject_bug,
        mode=resolved,
    )

    print(f"mode={run.mode}")
    print(f"trace_id={trace_id}")
    print(f"flags={run.flags}")
    print(f"tools={run.tool_names()}")
    print(run.result.model_dump_json(indent=2))
    print(
        "\nDebug tip: search the console/Langfuse UI for this trace_id, then "
        "inspect execute_tool spans for gen_ai.tool.call.arguments "
        "(country_code) vs the supervisor exception.carrier / location."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

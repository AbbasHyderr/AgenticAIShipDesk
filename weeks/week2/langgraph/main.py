"""Invoke / resume the Week 2 LangGraph multi-carrier triage graph.

Examples:
  docker compose up -d
  py -3 main.py run --sample customs --thread t-customs --offline
  py -3 main.py run --sample reroute_demo --thread t-hitl --offline
  # kill the process here if testing durability, then:
  py -3 main.py resume --thread t-hitl --decision approved
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langgraph.types import Command

from graph.build_graph import build_graph
from graph.checkpointer import open_checkpointer
from graph.state import ExceptionEvent, TriageState
from observability.instrumentation import setup_tracing

_REPO_ROOT = Path(__file__).resolve().parents[1]
# Track-root .env (OpenRouter / OTEL → Langfuse)
for _parent in Path(__file__).resolve().parents:
    if (_parent / "weeks").is_dir() and (_parent / ".env.example").is_file():
        load_dotenv(_parent / ".env")
        break
load_dotenv(_REPO_ROOT / ".env")
setup_tracing()

SAMPLES: dict[str, ExceptionEvent] = {
    "customs": {
        "shipment_id": "SHIP-HE-001",
        "carrier": "dhl",
        "event_code": "HE",
        "raw_payload": {
            "location_country": "CN",
            "occurred_at": "2026-02-17T09:30:00Z",
        },
    },
    "cold_chain": {
        "shipment_id": "SHIP-CC-002",
        "carrier": "maersk",
        "event_code": "XL",
        "raw_payload": {
            "location_country": "NL",
            "occurred_at": "2026-03-04T11:15:00Z",
            "kind": "cold_chain",
        },
    },
    "missed_scan": {
        "shipment_id": "SHIP-XL-003",
        "carrier": "regional_ground",
        "event_code": "XL",
        "raw_payload": {
            "location_country": "US",
            "occurred_at": "2026-04-09T18:00:00Z",
        },
    },
    "missing": {
        "shipment_id": "SHIP-MISSING",
        "carrier": "dhl",
        "event_code": "HE",
        "raw_payload": {
            "location_country": "US",
            "occurred_at": "2026-01-01T00:00:00Z",
        },
    },
    "reroute_demo": {
        "shipment_id": "SHIP-XL-003",
        "carrier": "regional_ground",
        "event_code": "XL",
        "raw_payload": {
            "location_country": "US",
            "occurred_at": "2026-04-09T18:00:00Z",
            "force_reroute": True,
        },
    },
}


def _initial_state(event: ExceptionEvent) -> TriageState:
    return {
        "event": event,
        "carrier_findings": [],
        "triage_result": None,
        "needs_human_approval": False,
        "human_decision": None,
        "trace_id": None,
    }


def _config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def _interrupt_values(snapshot) -> list[Any]:
    values: list[Any] = []
    for task in getattr(snapshot, "tasks", None) or ():
        for intr in getattr(task, "interrupts", None) or ():
            values.append(getattr(intr, "value", intr))
    return values


def _print_result(label: str, state: dict[str, Any], *, interrupted: bool, payloads: list[Any]):
    print(f"=== {label} ===")
    if state.get("trace_id"):
        print(f"TRACE_ID: {state.get('trace_id')}")
    if interrupted:
        print("STATUS: interrupted (awaiting human decision)")
        print("INTERRUPT_PAYLOAD:")
        print(json.dumps(payloads, indent=2, default=str))
        print(
            "Resume with:\n"
            f"  py -3 main.py resume --thread {_active_thread} --decision approved|rejected"
        )
        return
    print("STATUS: completed")
    print("TRIAGE_RESULT:")
    print(json.dumps(state.get("triage_result"), indent=2, default=str))
    print("HUMAN:")
    print(
        json.dumps(
            {
                "needs_human_approval": state.get("needs_human_approval"),
                "human_decision": state.get("human_decision"),
            },
            indent=2,
        )
    )


_active_thread = ""


def cmd_run(args: argparse.Namespace) -> int:
    global _active_thread
    _active_thread = args.thread

    if args.offline:
        os.environ["WEEK2_OFFLINE"] = "1"

    if args.sample:
        event = SAMPLES[args.sample]
    else:
        event = {
            "shipment_id": args.shipment_id,
            "carrier": args.carrier,
            "event_code": args.event_code,
            "raw_payload": json.loads(args.raw_payload or "{}"),
        }

    backend = args.checkpointer
    with open_checkpointer(backend=backend) as checkpointer:
        graph = build_graph(checkpointer)
        config = _config(args.thread)
        graph.invoke(_initial_state(event), config)
        snapshot = graph.get_state(config)
        payloads = _interrupt_values(snapshot)
        interrupted = bool(payloads) or bool(snapshot.next)
        _print_result(
            f"run thread={args.thread}",
            snapshot.values,
            interrupted=interrupted,
            payloads=payloads,
        )
    return 0


def cmd_resume(args: argparse.Namespace) -> int:
    global _active_thread
    _active_thread = args.thread

    backend = args.checkpointer
    with open_checkpointer(backend=backend) as checkpointer:
        graph = build_graph(checkpointer)
        config = _config(args.thread)
        graph.invoke(Command(resume=args.decision), config)
        snapshot = graph.get_state(config)
        payloads = _interrupt_values(snapshot)
        interrupted = bool(payloads) or bool(snapshot.next)
        _print_result(
            f"resume thread={args.thread}",
            snapshot.values,
            interrupted=interrupted,
            payloads=payloads,
        )
    return 0


def cmd_state(args: argparse.Namespace) -> int:
    with open_checkpointer(backend=args.checkpointer) as checkpointer:
        graph = build_graph(checkpointer)
        snapshot = graph.get_state(_config(args.thread))
        print(json.dumps(
            {
                "next": list(snapshot.next or ()),
                "values": snapshot.values,
                "interrupts": _interrupt_values(snapshot),
            },
            indent=2,
            default=str,
        ))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Week 2 LangGraph multi-carrier triage")
    p.add_argument(
        "--checkpointer",
        choices=("postgres", "sqlite", "memory"),
        default="postgres",
        help="postgres (Docker) or sqlite (local durable file); memory = ephemeral only",
    )
    sub = p.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Start a triage on a new or existing thread_id")
    run.add_argument("--thread", required=True, help="Durable thread_id")
    run.add_argument("--sample", choices=sorted(SAMPLES), help="Built-in fixture event")
    run.add_argument("--shipment-id")
    run.add_argument("--carrier", choices=("dhl", "maersk", "regional_ground"))
    run.add_argument("--event-code", default="XL")
    run.add_argument("--raw-payload", default="{}")
    run.add_argument(
        "--offline",
        action="store_true",
        help="Skip OpenRouter; use fixture heuristics (good for HITL demos)",
    )
    run.set_defaults(func=cmd_run)

    resume = sub.add_parser("resume", help="Resume an interrupted thread")
    resume.add_argument("--thread", required=True)
    resume.add_argument("--decision", required=True, choices=("approved", "rejected"))
    resume.set_defaults(func=cmd_resume)

    state = sub.add_parser("state", help="Print checkpoint state for a thread")
    state.add_argument("--thread", required=True)
    state.set_defaults(func=cmd_state)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "run" and not args.sample:
        if not (args.shipment_id and args.carrier):
            parser.error("Provide --sample or both --shipment-id and --carrier")
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        if "Connection" in type(exc).__name__ or "connect" in str(exc).lower():
            print(
                "Hint: start Postgres with `docker compose up -d` "
                "or pass `--checkpointer memory` for a non-durable dry-run.",
                file=sys.stderr,
            )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

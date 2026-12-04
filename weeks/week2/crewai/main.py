"""CLI for Week 2 Phase 3 — CrewAI Crew + Flow triage.

Examples:
  py -3 main.py crew --sample customs --offline
  py -3 main.py flow --sample reroute_demo --thread t-flow --offline
  py -3 main.py flow-resume --thread t-flow --decision approved
  py -3 main.py compare --sample cold_chain --offline
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

from common.samples import SAMPLES
from crew_version.crew import run_crew
from flow_version.triage_flow import resume_flow, run_flow

_REPO_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(_REPO_ROOT / ".env")


def _print(payload: dict) -> None:
    print(json.dumps(payload, indent=2, default=str))


def _event_from_args(args: argparse.Namespace):
    if args.sample:
        return SAMPLES[args.sample]
    raise SystemExit("Provide --sample")


def cmd_crew(args: argparse.Namespace) -> int:
    event = _event_from_args(args)
    _print(run_crew(event, offline=args.offline))
    return 0


def cmd_flow(args: argparse.Namespace) -> int:
    event = _event_from_args(args)
    _print(
        run_flow(event, thread_id=args.thread, offline=args.offline)
    )
    return 0


def cmd_flow_resume(args: argparse.Namespace) -> int:
    _print(resume_flow(args.thread, args.decision))
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    event = _event_from_args(args)
    crew_out = run_crew(event, offline=args.offline)
    flow_out = run_flow(
        event, thread_id=args.thread or "compare-flow", offline=args.offline
    )
    _print({"crew": crew_out, "flow": flow_out})
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Week 2 CrewAI multi-carrier triage")
    sub = p.add_subparsers(dest="command", required=True)

    def add_sample(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--sample", required=True, choices=sorted(SAMPLES))
        sp.add_argument(
            "--offline",
            action="store_true",
            help="Use fixture heuristics (no OpenRouter / no hierarchical LLM)",
        )

    crew = sub.add_parser("crew", help="Hierarchical Crew (manager delegates)")
    add_sample(crew)
    crew.set_defaults(func=cmd_crew)

    flow = sub.add_parser("flow", help="Deterministic Flow (code routes)")
    add_sample(flow)
    flow.add_argument("--thread", default="flow-default")
    flow.set_defaults(func=cmd_flow)

    resume = sub.add_parser("flow-resume", help="Resume interrupted Flow HITL")
    resume.add_argument("--thread", required=True)
    resume.add_argument("--decision", required=True, choices=("approved", "rejected"))
    resume.set_defaults(func=cmd_flow_resume)

    compare = sub.add_parser("compare", help="Run Crew + Flow on the same sample")
    add_sample(compare)
    compare.add_argument("--thread", default="compare-flow")
    compare.set_defaults(func=cmd_compare)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
